"""Download and verify the official Dual Data Alignment (DDA) checkpoint.

Usage (from backend/):
    python -m scripts.download_dda_model
    python -m scripts.download_dda_model --dir /path/outside/repo --verify-load

Downloads `DDA_ckpt.pth` (~1.26 GB) from `Junwei-Xi/Dual-Data-Alignment` using
Hugging Face Hub (supports resuming interrupted transfers), verifies byte size
and SHA-256 integrity, and stores it outside the Git-tracked source tree without
ever overwriting an already-verified file with an unverified download.
"""

import argparse
import os
import shutil
import sys
from pathlib import Path

from huggingface_hub import hf_hub_download

from app.config import BACKEND_DIR
from app.vision.authenticity.dda_model import (
    DDA_CKPT_FILENAME,
    DDA_EXPECTED_SHA256,
    DDA_EXPECTED_SIZE_BYTES,
    DDA_HF_REPO_ID,
    DDA_HF_REVISION,
    load_verified_dda_checkpoint,
    verify_checkpoint_integrity,
)

DEFAULT_MODEL_DIR = Path.home() / ".cache" / "civicfix" / "models" / "dda"


def resolve_target_path(output_dir: Path | None = None, checkpoint_path: Path | None = None) -> Path:
    if checkpoint_path is not None:
        return checkpoint_path.expanduser().resolve()
    env_path = os.getenv("VISION_DDA_CHECKPOINT_PATH", "").strip()
    if env_path and output_dir is None:
        return Path(env_path).expanduser().resolve()
    target_dir = (output_dir or DEFAULT_MODEL_DIR).expanduser().resolve()
    return target_dir / DDA_CKPT_FILENAME


def ensure_outside_git_tree(target_path: Path) -> None:
    repo_root = BACKEND_DIR.parent.resolve()
    if target_path.is_relative_to(repo_root):
        raise ValueError(
            f"Refusing to place 1.26 GB checkpoint inside Git repository ({repo_root}). "
            f"Choose a path outside the repo, e.g. {DEFAULT_MODEL_DIR}."
        )


def download_and_verify_checkpoint(
    target_path: Path,
    *,
    force: bool = False,
    verify_load: bool = False,
) -> Path:
    ensure_outside_git_tree(target_path)

    if target_path.exists() and not force:
        try:
            verify_checkpoint_integrity(target_path)
            print(f"Verified existing checkpoint at {target_path}")
            if verify_load:
                _, meta = load_verified_dda_checkpoint(target_path, device="cpu")
                print(
                    f"Strict load OK: tensors={meta['tensor_count']}, "
                    f"params={meta['param_count']:,}, steps={meta['total_steps']}"
                )
            return target_path
        except Exception as exc:
            print(f"Existing file at {target_path} failed verification ({exc}); re-downloading.")

    print(
        f"Downloading {DDA_CKPT_FILENAME} ({DDA_EXPECTED_SIZE_BYTES:,} bytes) "
        f"from {DDA_HF_REPO_ID}@{DDA_HF_REVISION[:8]}..."
    )
    cached_path = Path(
        hf_hub_download(
            repo_id=DDA_HF_REPO_ID,
            filename=DDA_CKPT_FILENAME,
            revision=DDA_HF_REVISION,
        )
    ).resolve()

    verify_checkpoint_integrity(cached_path)
    print(f"Verified SHA-256: {DDA_EXPECTED_SHA256}")

    target_path.parent.mkdir(parents=True, exist_ok=True)
    if cached_path != target_path:
        temp_path = target_path.with_suffix(".pth.tmp")
        shutil.copy2(cached_path, temp_path)
        verify_checkpoint_integrity(temp_path)
        os.replace(temp_path, target_path)

    if verify_load:
        _, meta = load_verified_dda_checkpoint(target_path, device="cpu")
        print(
            f"Strict load OK: tensors={meta['tensor_count']}, "
            f"params={meta['param_count']:,}, steps={meta['total_steps']}"
        )

    print(f"Ready: {target_path}")
    print(f"To configure explicitly in backend/.env:\nVISION_DDA_CHECKPOINT_PATH={target_path}")
    return target_path


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Download and verify the official DDA checkpoint.")
    parser.add_argument("--dir", type=Path, default=None, help="Directory outside repo to store DDA_ckpt.pth")
    parser.add_argument("--checkpoint-path", type=Path, default=None, help="Explicit target file path")
    parser.add_argument("--force", action="store_true", help="Re-verify and replace existing target file")
    parser.add_argument("--verify-load", action="store_true", help="Verify strict=True PyTorch loading")
    args = parser.parse_args(argv)

    target = resolve_target_path(args.dir, args.checkpoint_path)
    try:
        download_and_verify_checkpoint(target, force=args.force, verify_load=args.verify_load)
    except Exception as exc:
        print(f"FAILED: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

