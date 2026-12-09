# Portions of this file are adapted from:
# 1. Meta Platforms, Inc. DINOv2 (https://github.com/facebookresearch/dinov2)
#    Copyright (c) Meta Platforms, Inc. and affiliates.
#    Licensed under the Apache License, Version 2.0.
# 2. Dual Data Alignment (https://github.com/roy-ch/Dual-Data-Alignment)
#    Licensed under the Apache License, Version 2.0.
#
# Modifications for CivicFix AI:
# - Self-contained inference-only DINOv2 ViT-L/14 (no registers) + custom LoRA
#   module definitions using PyTorch native scaled_dot_product_attention.
# - Strict SHA-256, size, tensor-count, parameter-count, and strict=True
#   state_dict verification against Junwei-Xi/Dual-Data-Alignment (DDA_ckpt.pth).

"""Verified Dual Data Alignment (DDA) model architecture and strict checkpoint loader."""

import hashlib
import logging
import math
from functools import partial
from pathlib import Path
from typing import Any, Callable, Optional, Tuple, TypeVar, Union, cast

import numpy as np
import torch
import torch.nn as nn
import torch.nn.functional as F
from torch import Tensor
from torch.nn.init import trunc_normal_

logger = logging.getLogger(__name__)

# Official verified checkpoint metadata (Junwei-Xi/Dual-Data-Alignment)
DDA_HF_REPO_ID = "Junwei-Xi/Dual-Data-Alignment"
DDA_HF_REVISION = "4390d9023899196b437480bb6a441915ef5d816c"
DDA_CKPT_FILENAME = "DDA_ckpt.pth"
DDA_EXPECTED_SIZE_BYTES = 1_255_621_296
DDA_EXPECTED_SHA256 = "b27a31d39374803ddeff02bfabb2be76e190b04300490cddfafb24f683f37e3e"
DDA_EXPECTED_TENSOR_COUNT = 537
DDA_EXPECTED_PARAM_COUNT = 307_515_393

DDA_BACKBONE_NAME = "dinov2_vitl14"
DDA_EMBED_DIM = 1024
DDA_LORA_RANK = 8
DDA_LORA_ALPHA = 1.0
DDA_LORA_TARGETS = ("attn.qkv", "attn.proj", "mlp.fc1", "mlp.fc2")

DDA_MODEL_IDENTIFIER = "Junwei-Xi/Dual-Data-Alignment (dinov2_vitl14 + LoRA r=8)"
DDA_MODEL_VERSION = "dda-dinov2-vitl14-r8-step130000"


# ---------------------------------------------------------------------------
# Minimal DINOv2 ViT-L/14 Architecture (Apache 2.0, Meta Platforms, Inc.)
# ---------------------------------------------------------------------------

def _make_2tuple(x: Union[int, Tuple[int, int]]) -> Tuple[int, int]:
    if isinstance(x, tuple):
        if len(x) != 2:
            raise ValueError(f"Expected 2-tuple, got {x}")
        return x
    return (x, x)


class PatchEmbed(nn.Module):
    """2D image to patch embedding: (B, C, H, W) -> (B, N, D)."""

    def __init__(
        self,
        img_size: Union[int, Tuple[int, int]] = 224,
        patch_size: Union[int, Tuple[int, int]] = 16,
        in_chans: int = 3,
        embed_dim: int = 768,
        norm_layer: Optional[Callable] = None,
        flatten_embedding: bool = True,
    ) -> None:
        super().__init__()
        image_hw = _make_2tuple(img_size)
        patch_hw = _make_2tuple(patch_size)
        patch_grid_size = (image_hw[0] // patch_hw[0], image_hw[1] // patch_hw[1])

        self.img_size = image_hw
        self.patch_size = patch_hw
        self.patches_resolution = patch_grid_size
        self.num_patches = patch_grid_size[0] * patch_grid_size[1]
        self.in_chans = in_chans
        self.embed_dim = embed_dim
        self.flatten_embedding = flatten_embedding

        self.proj = nn.Conv2d(in_chans, embed_dim, kernel_size=patch_hw, stride=patch_hw)
        self.norm = norm_layer(embed_dim) if norm_layer else nn.Identity()

    def forward(self, x: Tensor) -> Tensor:
        _, _, h, w = x.shape
        patch_h, patch_w = self.patch_size
        if h % patch_h != 0 or w % patch_w != 0:
            raise ValueError(f"Input spatial dims ({h}, {w}) must be divisible by patch size {self.patch_size}.")
        x = self.proj(x)
        h_out, w_out = x.size(2), x.size(3)
        x = x.flatten(2).transpose(1, 2)
        x = self.norm(x)
        if not self.flatten_embedding:
            x = x.reshape(-1, h_out, w_out, self.embed_dim)
        return x


class Mlp(nn.Module):
    def __init__(
        self,
        in_features: int,
        hidden_features: Optional[int] = None,
        out_features: Optional[int] = None,
        act_layer: Callable[..., nn.Module] = nn.GELU,
        drop: float = 0.0,
        bias: bool = True,
    ) -> None:
        super().__init__()
        out_features = out_features or in_features
        hidden_features = hidden_features or in_features
        self.fc1 = nn.Linear(in_features, hidden_features, bias=bias)
        self.act = act_layer()
        self.fc2 = nn.Linear(hidden_features, out_features, bias=bias)
        self.drop = nn.Dropout(drop)

    def forward(self, x: Tensor) -> Tensor:
        x = self.fc1(x)
        x = self.act(x)
        x = self.drop(x)
        x = self.fc2(x)
        x = self.drop(x)
        return x


class LayerScale(nn.Module):
    def __init__(
        self,
        dim: int,
        init_values: Union[float, Tensor] = 1e-5,
        inplace: bool = False,
    ) -> None:
        super().__init__()
        self.inplace = inplace
        self.init_values = init_values
        self.gamma = nn.Parameter(torch.empty(dim))
        self.reset_parameters()

    def reset_parameters(self) -> None:
        if isinstance(self.init_values, Tensor):
            with torch.no_grad():
                self.gamma.copy_(self.init_values)
        else:
            nn.init.constant_(self.gamma, self.init_values)

    def forward(self, x: Tensor) -> Tensor:
        return x.mul_(self.gamma) if self.inplace else x * self.gamma


class Attention(nn.Module):
    def __init__(
        self,
        dim: int,
        num_heads: int = 8,
        qkv_bias: bool = False,
        proj_bias: bool = True,
        attn_drop: float = 0.0,
        proj_drop: float = 0.0,
    ) -> None:
        super().__init__()
        self.dim = dim
        self.num_heads = num_heads
        head_dim = dim // num_heads
        self.scale = head_dim**-0.5

        self.qkv = nn.Linear(dim, dim * 3, bias=qkv_bias)
        self.attn_drop = attn_drop
        self.proj = nn.Linear(dim, dim, bias=proj_bias)
        self.proj_drop = nn.Dropout(proj_drop)

    def forward(self, x: Tensor, is_causal: bool = False) -> Tensor:
        b, n, c = x.shape
        qkv = self.qkv(x).reshape(b, n, 3, self.num_heads, c // self.num_heads)
        q, k, v = torch.unbind(qkv, 2)
        q, k, v = (t.transpose(1, 2) for t in (q, k, v))
        x = F.scaled_dot_product_attention(
            q,
            k,
            v,
            attn_mask=None,
            dropout_p=self.attn_drop if self.training else 0.0,
            is_causal=is_causal,
        )
        x = x.transpose(1, 2).contiguous().view(b, n, c)
        x = self.proj_drop(self.proj(x))
        return x


class MemEffAttention(Attention):
    """Matches Meta DINOv2 module hierarchy while executing PyTorch SDPA."""

    def forward(self, x: Tensor, is_causal: bool = False, attn_bias: Any = None) -> Tensor:
        if attn_bias is not None:
            raise AssertionError("Nested tensor attn_bias is not supported without xFormers.")
        return super().forward(x, is_causal=is_causal)


class Block(nn.Module):
    def __init__(
        self,
        dim: int,
        num_heads: int,
        mlp_ratio: float = 4.0,
        qkv_bias: bool = False,
        proj_bias: bool = True,
        ffn_bias: bool = True,
        drop: float = 0.0,
        attn_drop: float = 0.0,
        init_values: Optional[float] = None,
        drop_path: float = 0.0,
        act_layer: Callable[..., nn.Module] = nn.GELU,
        norm_layer: Callable[..., nn.Module] = nn.LayerNorm,
        attn_class: Callable[..., nn.Module] = Attention,
        ffn_layer: Callable[..., nn.Module] = Mlp,
    ) -> None:
        super().__init__()
        self.norm1 = norm_layer(dim)
        self.attn = attn_class(
            dim,
            num_heads=num_heads,
            qkv_bias=qkv_bias,
            proj_bias=proj_bias,
            attn_drop=attn_drop,
            proj_drop=drop,
        )
        self.ls1 = LayerScale(dim, init_values=init_values) if init_values else nn.Identity()
        self.drop_path1 = nn.Identity()

        self.norm2 = norm_layer(dim)
        mlp_hidden_dim = int(dim * mlp_ratio)
        self.mlp = ffn_layer(
            in_features=dim,
            hidden_features=mlp_hidden_dim,
            act_layer=act_layer,
            drop=drop,
            bias=ffn_bias,
        )
        self.ls2 = LayerScale(dim, init_values=init_values) if init_values else nn.Identity()
        self.drop_path2 = nn.Identity()
        self.sample_drop_ratio = drop_path

    def forward(self, x: Tensor) -> Tensor:
        x = x + self.ls1(self.attn(self.norm1(x)))
        x = x + self.ls2(self.mlp(self.norm2(x)))
        return x


class NestedTensorBlock(Block):
    def forward(self, x: Tensor) -> Tensor:
        if not isinstance(x, Tensor):
            raise TypeError("Expected Tensor input for inference.")
        return super().forward(x)


class DinoVisionTransformer(nn.Module):
    """Inference-only Meta DINOv2 ViT matching official state_dict parameter keys."""

    def __init__(
        self,
        img_size: int = 518,
        patch_size: int = 14,
        in_chans: int = 3,
        embed_dim: int = 1024,
        depth: int = 24,
        num_heads: int = 16,
        mlp_ratio: float = 4.0,
        qkv_bias: bool = True,
        ffn_bias: bool = True,
        proj_bias: bool = True,
        drop_path_rate: float = 0.0,
        init_values: Optional[float] = 1.0,
        embed_layer: Callable[..., nn.Module] = PatchEmbed,
        act_layer: Callable[..., nn.Module] = nn.GELU,
        block_fn: Callable[..., nn.Module] = partial(NestedTensorBlock, attn_class=MemEffAttention),
        num_register_tokens: int = 0,
        interpolate_antialias: bool = False,
        interpolate_offset: float = 0.1,
    ) -> None:
        super().__init__()
        norm_layer = partial(nn.LayerNorm, eps=1e-6)

        self.num_features = self.embed_dim = embed_dim
        self.num_tokens = 1
        self.n_blocks = depth
        self.num_heads = num_heads
        self.patch_size = patch_size
        self.num_register_tokens = num_register_tokens
        self.interpolate_antialias = interpolate_antialias
        self.interpolate_offset = interpolate_offset

        self.patch_embed = embed_layer(
            img_size=img_size, patch_size=patch_size, in_chans=in_chans, embed_dim=embed_dim
        )
        num_patches = cast(int, self.patch_embed.num_patches)

        self.cls_token = nn.Parameter(torch.zeros(1, 1, embed_dim))
        self.pos_embed = nn.Parameter(torch.zeros(1, num_patches + self.num_tokens, embed_dim))
        self.register_tokens = (
            nn.Parameter(torch.zeros(1, num_register_tokens, embed_dim))
            if num_register_tokens
            else None
        )

        dpr = np.linspace(0, drop_path_rate, depth).tolist()
        self.blocks = nn.ModuleList(
            [
                block_fn(
                    dim=embed_dim,
                    num_heads=num_heads,
                    mlp_ratio=mlp_ratio,
                    qkv_bias=qkv_bias,
                    proj_bias=proj_bias,
                    ffn_bias=ffn_bias,
                    drop_path=dpr[i],
                    norm_layer=norm_layer,
                    act_layer=act_layer,
                    ffn_layer=Mlp,
                    init_values=init_values,
                )
                for i in range(depth)
            ]
        )

        self.norm = norm_layer(embed_dim)
        self.head = nn.Identity()
        self.mask_token = nn.Parameter(torch.zeros(1, embed_dim))
        self._init_weights()

    def _init_weights(self) -> None:
        trunc_normal_(self.pos_embed, std=0.02)
        nn.init.normal_(self.cls_token, std=1e-6)
        if self.register_tokens is not None:
            nn.init.normal_(self.register_tokens, std=1e-6)

    def interpolate_pos_encoding(self, x: Tensor, w: int, h: int) -> Tensor:
        previous_dtype = x.dtype
        npatch = x.shape[1] - 1
        n_stored = self.pos_embed.shape[1] - 1
        if npatch == n_stored and w == h:
            return self.pos_embed
        pos_embed = self.pos_embed.float()
        class_pos_embed = pos_embed[:, 0]
        patch_pos_embed = pos_embed[:, 1:]
        dim = x.shape[-1]
        w0 = w // self.patch_size
        h0 = h // self.patch_size
        m_side = int(math.sqrt(n_stored))
        if n_stored != m_side * m_side:
            raise ValueError(f"Non-square stored positional embedding count: {n_stored}")

        kwargs: dict[str, Any] = {}
        if self.interpolate_offset:
            sx = float(w0 + self.interpolate_offset) / m_side
            sy = float(h0 + self.interpolate_offset) / m_side
            kwargs["scale_factor"] = (sx, sy)
        else:
            kwargs["size"] = (w0, h0)

        patch_pos_embed = F.interpolate(
            patch_pos_embed.reshape(1, m_side, m_side, dim).permute(0, 3, 1, 2),
            mode="bicubic",
            antialias=self.interpolate_antialias,
            **kwargs,
        )
        if (w0, h0) != patch_pos_embed.shape[-2:]:
            raise AssertionError(
                f"Interpolated grid mismatch: expected {(w0, h0)}, got {patch_pos_embed.shape[-2:]}"
            )
        patch_pos_embed = patch_pos_embed.permute(0, 2, 3, 1).view(1, -1, dim)
        return torch.cat((class_pos_embed.unsqueeze(0), patch_pos_embed), dim=1).to(previous_dtype)

    def prepare_tokens_with_masks(self, x: Tensor) -> Tensor:
        _, _, w, h = x.shape
        x = self.patch_embed(x)
        x = torch.cat((self.cls_token.expand(x.shape[0], -1, -1), x), dim=1)
        x = x + self.interpolate_pos_encoding(x, w, h)
        if self.register_tokens is not None:
            x = torch.cat(
                (
                    x[:, :1],
                    self.register_tokens.expand(x.shape[0], -1, -1),
                    x[:, 1:],
                ),
                dim=1,
            )
        return x

    def forward_features(self, x: Tensor) -> dict[str, Tensor]:
        x = self.prepare_tokens_with_masks(x)
        for blk in self.blocks:
            x = blk(x)
        x_norm = self.norm(x)
        return {
            "x_norm_clstoken": x_norm[:, 0],
            "x_norm_regtokens": x_norm[:, 1 : self.num_register_tokens + 1],
            "x_norm_patchtokens": x_norm[:, self.num_register_tokens + 1 :],
            "x_prenorm": x,
        }

    def forward(self, x: Tensor) -> Tensor:
        ret = self.forward_features(x)
        return self.head(ret["x_norm_clstoken"])


def build_dinov2_vitl14() -> DinoVisionTransformer:
    """Instantiate uninitialized DINOv2 ViT-L/14 (no registers) matching official config."""
    return DinoVisionTransformer(
        img_size=518,
        patch_size=14,
        embed_dim=DDA_EMBED_DIM,
        depth=24,
        num_heads=16,
        mlp_ratio=4.0,
        init_values=1.0,
        num_register_tokens=0,
        interpolate_antialias=False,
        interpolate_offset=0.1,
    )


# ---------------------------------------------------------------------------
# Dual Data Alignment Custom LoRA & Wrapper (Apache 2.0, roy-ch/Dual-Data-Alignment)
# ---------------------------------------------------------------------------

class LoRALayer(nn.Module):
    def __init__(self, in_dim: int, out_dim: int, rank: int = 8, alpha: float = 1.0) -> None:
        super().__init__()
        self.alpha = alpha
        self.rank = rank
        self.lora_A = nn.Parameter(torch.zeros((rank, in_dim)))
        self.lora_B = nn.Parameter(torch.zeros((out_dim, rank)))
        nn.init.kaiming_uniform_(self.lora_A, a=math.sqrt(5))
        nn.init.zeros_(self.lora_B)

    def forward(self, x: Tensor) -> Tensor:
        lora_out = torch.einsum("...d, rd -> ...r", x, self.lora_A)
        lora_out = torch.einsum("...r, or -> ...o", lora_out, self.lora_B)
        return lora_out * (self.alpha / self.rank)


class LoRALinear(nn.Module):
    def __init__(
        self,
        original_layer: nn.Linear,
        rank: int = 8,
        alpha: float = 1.0,
        trainable_orig: bool = False,
    ) -> None:
        super().__init__()
        self.original_layer = original_layer
        if not trainable_orig:
            for param in self.original_layer.parameters():
                param.requires_grad = False
        self.lora = LoRALayer(original_layer.in_features, original_layer.out_features, rank, alpha)

    def forward(self, x: Tensor) -> Tensor:
        original_output = self.original_layer(x)
        lora_output = self.lora(x)
        if original_output.shape != lora_output.shape:
            raise ValueError(
                f"dimension mismatch: original output {original_output.shape}, "
                f"LoRA output {lora_output.shape}"
            )
        return original_output + lora_output

    def __getattr__(self, name: str) -> Any:
        if name == "weight":
            return self.original_layer.weight
        if name == "bias":
            return self.original_layer.bias
        return super().__getattr__(name)


def _get_submodule(model: nn.Module, submodule_name: str) -> nn.Module:
    if not submodule_name:
        return model
    current_module: Any = model
    for part in submodule_name.split("."):
        current_module = current_module[int(part)] if part.isdigit() else getattr(current_module, part)
    return current_module


ModelT = TypeVar("ModelT", bound=nn.Module)


def apply_lora_to_linear_layers(
    model: ModelT,
    rank: int = DDA_LORA_RANK,
    alpha: float = DDA_LORA_ALPHA,
    target_modules: Tuple[str, ...] = DDA_LORA_TARGETS,
    trainable_orig: bool = False,
) -> ModelT:
    """Replace target nn.Linear submodules with DDA LoRALinear wrappers."""
    for name, module in list(model.named_modules()):
        if not any(target in name for target in target_modules):
            continue
        if isinstance(module, nn.Linear):
            parent_name, _, child_name = name.rpartition(".")
            parent = model if not parent_name else _get_submodule(model, parent_name)
            setattr(parent, child_name, LoRALinear(module, rank, alpha, trainable_orig))
    return model


class DINOv2Model(nn.Module):
    def __init__(self, name: str = DDA_BACKBONE_NAME, num_classes: int = 1) -> None:
        super().__init__()
        if name != DDA_BACKBONE_NAME:
            raise ValueError(f"Unsupported DDA backbone '{name}'. Expected '{DDA_BACKBONE_NAME}'.")
        self.model = build_dinov2_vitl14()
        self.fc = nn.Linear(DDA_EMBED_DIM, num_classes)

    def forward(self, x: Tensor, return_feature: bool = False) -> Union[Tensor, Tuple[Tensor, Tensor]]:
        features = self.model.forward_features(x)["x_norm_clstoken"]
        logits = self.fc(features)
        if return_feature:
            return features, logits
        return logits


class DINOv2ModelWithLoRA(nn.Module):
    """Exact DDA architecture matching `ckpt['model']` in `DDA_ckpt.pth`."""

    def __init__(
        self,
        name: str = DDA_BACKBONE_NAME,
        num_classes: int = 1,
        lora_rank: int = DDA_LORA_RANK,
        lora_alpha: float = DDA_LORA_ALPHA,
        lora_targets: Tuple[str, ...] = DDA_LORA_TARGETS,
    ) -> None:
        super().__init__()
        self.name = name
        self.base_model = DINOv2Model(name=name, num_classes=num_classes)
        self.base_model.model = apply_lora_to_linear_layers(
            self.base_model.model,
            rank=lora_rank,
            alpha=lora_alpha,
            target_modules=lora_targets,
            trainable_orig=False,
        )

    def forward(self, x: Tensor, return_feature: bool = False) -> Union[Tensor, Tuple[Tensor, Tensor]]:
        return self.base_model(x, return_feature=return_feature)


def build_dda_model() -> DINOv2ModelWithLoRA:
    """Construct an uninitialized DDA model matching the official checkpoint layout."""
    return DINOv2ModelWithLoRA(
        name=DDA_BACKBONE_NAME,
        num_classes=1,
        lora_rank=DDA_LORA_RANK,
        lora_alpha=DDA_LORA_ALPHA,
        lora_targets=DDA_LORA_TARGETS,
    )


# ---------------------------------------------------------------------------
# Checkpoint Verification & Strict Loading
# ---------------------------------------------------------------------------

def compute_file_sha256(path: Path, chunk_size: int = 8 * 1024 * 1024) -> str:
    """Compute SHA-256 hex digest of a file without loading it all into memory."""
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        while chunk := handle.read(chunk_size):
            digest.update(chunk)
    return digest.hexdigest()


def verify_checkpoint_integrity(
    path: Path,
    *,
    expected_sha256: Optional[str] = DDA_EXPECTED_SHA256,
    expected_size_bytes: Optional[int] = DDA_EXPECTED_SIZE_BYTES,
) -> str:
    """Verify checkpoint existence, file size, and SHA-256 digest before loading."""
    if not path.is_file():
        raise FileNotFoundError("DDA checkpoint file does not exist.")
    actual_size = path.stat().st_size
    if expected_size_bytes is not None and actual_size != expected_size_bytes:
        raise ValueError(
            f"DDA checkpoint size mismatch: expected {expected_size_bytes} bytes, got {actual_size} bytes."
        )
    actual_sha256 = compute_file_sha256(path)
    if expected_sha256 is not None and actual_sha256.lower() != expected_sha256.lower():
        raise ValueError(
            f"DDA checkpoint SHA-256 mismatch: expected {expected_sha256}, got {actual_sha256}."
        )
    return actual_sha256


def load_verified_dda_checkpoint(
    checkpoint_path: Path,
    *,
    device: str = "cpu",
    expected_sha256: Optional[str] = DDA_EXPECTED_SHA256,
    expected_size_bytes: Optional[int] = DDA_EXPECTED_SIZE_BYTES,
    expected_tensor_count: Optional[int] = DDA_EXPECTED_TENSOR_COUNT,
    expected_param_count: Optional[int] = DDA_EXPECTED_PARAM_COUNT,
) -> Tuple[DINOv2ModelWithLoRA, dict[str, Any]]:
    """Verify checkpoint integrity and load weights into DDA with `strict=True`.

    Never uses `strict=False`. Raises explicit errors on missing files, digest
    mismatches, head shape mismatches, or missing/unexpected keys.
    """
    actual_sha256 = verify_checkpoint_integrity(
        checkpoint_path,
        expected_sha256=expected_sha256,
        expected_size_bytes=expected_size_bytes,
    )

    checkpoint = torch.load(checkpoint_path, map_location="cpu", weights_only=True)
    if not isinstance(checkpoint, dict) or "model" not in checkpoint:
        raise ValueError("Invalid DDA checkpoint structure: expected dict containing 'model' state_dict.")

    state_dict = checkpoint["model"]
    if not isinstance(state_dict, dict):
        raise ValueError("Invalid DDA checkpoint structure: 'model' entry must be a state_dict dict.")

    tensor_count = len(state_dict)
    if expected_tensor_count is not None and tensor_count != expected_tensor_count:
        raise ValueError(
            f"Unexpected tensor count in DDA checkpoint: expected {expected_tensor_count}, got {tensor_count}."
        )

    param_count = sum(tensor.numel() for tensor in state_dict.values())
    if expected_param_count is not None and param_count != expected_param_count:
        raise ValueError(
            f"Unexpected parameter count in DDA checkpoint: expected {expected_param_count}, got {param_count}."
        )

    fc_weight = state_dict.get("base_model.fc.weight")
    fc_bias = state_dict.get("base_model.fc.bias")
    if fc_weight is None or tuple(fc_weight.shape) != (1, DDA_EMBED_DIM):
        raise ValueError(
            f"Classifier head weight mismatch: expected (1, {DDA_EMBED_DIM}), "
            f"got {tuple(fc_weight.shape) if fc_weight is not None else None}."
        )
    if fc_bias is None or tuple(fc_bias.shape) != (1,):
        raise ValueError(
            f"Classifier head bias mismatch: expected (1,), "
            f"got {tuple(fc_bias.shape) if fc_bias is not None else None}."
        )

    model = build_dda_model()
    incompatible = model.load_state_dict(state_dict, strict=True)
    if incompatible.missing_keys or incompatible.unexpected_keys:
        raise RuntimeError(
            f"Strict state_dict mismatch: missing={incompatible.missing_keys}, "
            f"unexpected={incompatible.unexpected_keys}"
        )

    model.to(torch.device(device))
    model.eval()

    metadata = {
        "sha256": actual_sha256,
        "tensor_count": tensor_count,
        "param_count": param_count,
        "total_steps": checkpoint.get("total_steps"),
        "device": device,
    }
    return model, metadata

