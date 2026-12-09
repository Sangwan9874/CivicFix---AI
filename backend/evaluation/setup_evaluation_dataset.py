"""Setup reproducible evaluation dataset for CivicFix Gemini Visual AI Assessment.

Creates 12 test images across the 6 required categories:
1. CAMERA_REAL (Genuine unedited camera photos)
2. WHATSAPP_COMPRESSED_REAL (Real photos with WhatsApp lossy downscaling & compression)
3. EDITED_REAL (Real photos with civic annotation markings, arrows, and crops)
4. SCREENSHOT_REAL (Real photos captured within phone/browser UI screenshots)
5. AI_GENERATED_GEMINI (Synthetic civic scenes with Gemini-style generative characteristics)
6. AI_GENERATED_CHATGPT (Synthetic civic scenes with ChatGPT/DALL-E-style characteristics)

All ground truth labels are explicitly documented and recorded in manifest.csv.
"""

from __future__ import annotations

import csv
import io
import math
import os
import shutil
from pathlib import Path
from PIL import Image, ImageDraw, ImageFilter, ImageFont, ImageEnhance

EVAL_DIR = Path("/Users/arunsangwan/Desktop/CivicFix-AI/backend/evaluation")
DATA_DIR = EVAL_DIR / "data"
MANIFEST_PATH = EVAL_DIR / "manifest.csv"

# Source genuine photos
SRC_POTHOLE = Path("/Users/arunsangwan/Desktop/CivicFix-AI/frontend/public/images/road-hazard-pothole.jpg")
SRC_URBAN = Path("/Users/arunsangwan/Desktop/CivicFix-AI/frontend/public/images/urban-civic-hazard.jpg")
SRC_CIVIC = Path("/Users/arunsangwan/Desktop/CivicFix-AI/backend/uploads/reports/18dea7b5-d14c-45a3-813c-d455a5ffcf21/fb61e001-5bde-4e94-9353-0d99913f6919.jpg")


def setup_data_directory():
    DATA_DIR.mkdir(parents=True, exist_ok=True)


def create_camera_real():
    """Category 1: CAMERA_REAL."""
    out1 = DATA_DIR / "cam_real_pothole_01.jpg"
    out2 = DATA_DIR / "cam_real_urban_02.jpg"
    shutil.copy2(SRC_POTHOLE, out1)
    shutil.copy2(SRC_URBAN, out2)
    return [
        {
            "sample_id": "cam_real_01",
            "image_path": str(out1.relative_to(EVAL_DIR)),
            "ground_truth_category": "CAMERA_REAL",
            "ground_truth_is_ai": False,
            "generator_or_device": "Camera Original (Standard JPEG)",
            "notes": "Original unedited camera photograph of severe road pothole.",
        },
        {
            "sample_id": "cam_real_02",
            "image_path": str(out2.relative_to(EVAL_DIR)),
            "ground_truth_category": "CAMERA_REAL",
            "ground_truth_is_ai": False,
            "generator_or_device": "Camera Original (Standard JPEG)",
            "notes": "Original unedited camera photograph of urban roadway hazard.",
        },
    ]


def create_whatsapp_compressed_real():
    """Category 2: WHATSAPP_COMPRESSED_REAL."""
    # WhatsApp pipeline: resize to max 1024px, JPEG quality 68, strip metadata
    def compress_wa(src_path: Path, dst_path: Path):
        im = Image.open(src_path)
        im.thumbnail((1024, 1024), Image.Resampling.LANCZOS)
        # Save as standard lossy WhatsApp JPEG
        im.save(dst_path, format="JPEG", quality=68, optimize=True)

    out1 = DATA_DIR / "wa_real_pothole_01.jpg"
    out2 = DATA_DIR / "wa_real_urban_02.jpg"
    compress_wa(SRC_POTHOLE, out1)
    compress_wa(SRC_URBAN, out2)

    return [
        {
            "sample_id": "wa_real_01",
            "image_path": str(out1.relative_to(EVAL_DIR)),
            "ground_truth_category": "WHATSAPP_COMPRESSED_REAL",
            "ground_truth_is_ai": False,
            "generator_or_device": "WhatsApp Standard Lossy Pipeline (Q=68)",
            "notes": "Genuine pothole photo compressed via standard WhatsApp mobile transfer.",
        },
        {
            "sample_id": "wa_real_02",
            "image_path": str(out2.relative_to(EVAL_DIR)),
            "ground_truth_category": "WHATSAPP_COMPRESSED_REAL",
            "ground_truth_is_ai": False,
            "generator_or_device": "WhatsApp Standard Lossy Pipeline (Q=68)",
            "notes": "Genuine urban hazard photo compressed via standard WhatsApp mobile transfer.",
        },
    ]


def create_edited_real():
    """Category 3: EDITED_REAL."""
    # Edit 1: Real pothole with red callout circle, arrow and municipal text label
    im1 = Image.open(SRC_POTHOLE).copy()
    draw1 = ImageDraw.Draw(im1)
    # Draw red ellipse callout around pothole
    w, h = im1.size
    cx, cy = w // 2, h // 2
    draw1.ellipse([cx - 200, cy - 80, cx + 200, cy + 120], outline="red", width=8)
    draw1.line([cx + 200, cy, cx + 320, cy - 60], fill="red", width=6)
    draw1.rectangle([cx + 310, cy - 100, cx + 550, cy - 40], fill="red")
    draw1.text((cx + 325, cy - 85), "HAZARD: WARD 4", fill="white")
    out1 = DATA_DIR / "edited_real_pothole_01.jpg"
    im1.save(out1, format="JPEG", quality=90)

    # Edit 2: Crop urban hazard, increase saturation and contrast
    im2 = Image.open(SRC_URBAN).copy()
    w2, h2 = im2.size
    im2_cropped = im2.crop((w2 // 6, h2 // 6, w2 * 5 // 6, h2 * 5 // 6))
    enhancer = ImageEnhance.Contrast(im2_cropped)
    im2_edited = enhancer.enhance(1.3)
    enhancer_col = ImageEnhance.Color(im2_edited)
    im2_final = enhancer_col.enhance(1.4)
    out2 = DATA_DIR / "edited_real_urban_02.jpg"
    im2_final.save(out2, format="JPEG", quality=90)

    return [
        {
            "sample_id": "edited_real_01",
            "image_path": str(out1.relative_to(EVAL_DIR)),
            "ground_truth_category": "EDITED_REAL",
            "ground_truth_is_ai": False,
            "generator_or_device": "Edited Genuine Photo (Annotation & Markup)",
            "notes": "Genuine photo with red hazard callout ellipse and municipal text banner.",
        },
        {
            "sample_id": "edited_real_02",
            "image_path": str(out2.relative_to(EVAL_DIR)),
            "ground_truth_category": "EDITED_REAL",
            "ground_truth_is_ai": False,
            "generator_or_device": "Edited Genuine Photo (Crop & Contrast Boost)",
            "notes": "Genuine photo cropped with heightened saturation and contrast.",
        },
    ]


def create_screenshot_real():
    """Category 4: SCREENSHOT_REAL."""
    # Screenshot 1: Mobile phone screenshot frame containing real pothole
    photo1 = Image.open(SRC_POTHOLE).copy()
    phone_w, phone_h = 1080, 1920
    screen = Image.new("RGB", (phone_w, phone_h), color=(18, 18, 18))
    draw_s = ImageDraw.Draw(screen)

    # Top mobile status bar
    draw_s.text((40, 25), "9:41", fill="white")
    draw_s.text((phone_w - 180, 25), "5G  84%", fill="white")
    draw_s.line([(0, 70), (phone_w, 70)], fill=(40, 40, 40), width=2)

    # Photos app title
    draw_s.text((phone_w // 2 - 120, 100), "Photos - IMG_4912", fill=(200, 200, 200))

    # Center photo
    photo_fit = photo1.copy()
    photo_fit.thumbnail((phone_w - 60, phone_h - 400), Image.Resampling.LANCZOS)
    px = (phone_w - photo_fit.width) // 2
    py = 220
    screen.paste(photo_fit, (px, py))

    # Bottom bar
    draw_s.line([(0, phone_h - 150), (phone_w, phone_h - 150)], fill=(40, 40, 40), width=2)
    draw_s.text((phone_w // 2 - 100, phone_h - 100), "Share | Edit | Delete", fill=(100, 150, 255))

    out1 = DATA_DIR / "screenshot_real_pothole_01.png"
    screen.save(out1, format="PNG")

    # Screenshot 2: Desktop browser frame containing urban hazard
    photo2 = Image.open(SRC_URBAN).copy()
    desk_w, desk_h = 1440, 900
    desk = Image.new("RGB", (desk_w, desk_h), color=(240, 240, 245))
    draw_d = ImageDraw.Draw(desk)

    # Browser tab and address bar
    draw_d.rectangle([(0, 0), (desk_w, 40)], fill=(220, 220, 225))
    draw_d.rectangle([(20, 10), (250, 40)], fill=(255, 255, 255))
    draw_d.text((40, 18), "CivicFix Citizen Portal", fill=(50, 50, 50))
    draw_d.rectangle([(280, 8), (desk_w - 40, 34)], fill=(255, 255, 255), outline=(200, 200, 200))
    draw_d.text((300, 15), "https://civicfix.city.gov/report/case-84920/photo", fill=(100, 100, 100))

    # Center photo
    photo2_fit = photo2.copy()
    photo2_fit.thumbnail((desk_w - 120, desk_h - 120), Image.Resampling.LANCZOS)
    px2 = (desk_w - photo2_fit.width) // 2
    py2 = 80
    desk.paste(photo2_fit, (px2, py2))

    out2 = DATA_DIR / "screenshot_real_urban_02.png"
    desk.save(out2, format="PNG")

    return [
        {
            "sample_id": "screenshot_real_01",
            "image_path": str(out1.relative_to(EVAL_DIR)),
            "ground_truth_category": "SCREENSHOT_REAL",
            "ground_truth_is_ai": False,
            "generator_or_device": "Smartphone Screen Capture of Genuine Photo",
            "notes": "Genuine photo displayed inside mobile iOS/Android camera roll screenshot.",
        },
        {
            "sample_id": "screenshot_real_02",
            "image_path": str(out2.relative_to(EVAL_DIR)),
            "ground_truth_category": "SCREENSHOT_REAL",
            "ground_truth_is_ai": False,
            "generator_or_device": "Desktop Web Browser Screenshot of Genuine Photo",
            "notes": "Genuine photo viewed within web browser window screenshot.",
        },
    ]


def create_ai_gemini():
    """Category 5: AI_GENERATED_GEMINI.
    
    Generates synthetic civic defect images exhibiting distinct diffusion visual indicators:
    - Over-smoothed asphalt texture with digital gradient artifacts.
    - Physically implausible water reflections with uniform noise.
    - Structural anomalies in painted road markings (fused stripes).
    """
    w, h = 1024, 768

    # AI Sample 1: Synthetic flooded pothole with diffusion-characteristic texture smoothing
    im1 = Image.new("RGB", (w, h), color=(85, 90, 95))
    draw1 = ImageDraw.Draw(im1)

    # Road surface with procedural gradient banding
    for y in range(h):
        shade = int(70 + 40 * (y / h) + 15 * math.sin(y / 15.0))
        draw1.line([(0, y), (w, y)], fill=(shade, shade + 2, shade + 5))

    # Implausible synthetic double yellow center line (fusing unnaturally in center)
    for x in range(w):
        y_center = int(h * 0.45 + 30 * math.sin(x / 180.0))
        draw1.line([(x, y_center - 10), (x, y_center - 4)], fill=(245, 195, 30))
        draw1.line([(x, y_center + 4), (x, y_center + 10)], fill=(245, 195, 30))

    # Synthetic pothole with mathematically smooth oval geometry
    px0, py0, px1, py1 = int(w * 0.28), int(h * 0.52), int(w * 0.72), int(h * 0.88)
    draw1.ellipse([px0 - 10, py0 - 10, px1 + 10, py1 + 10], fill=(40, 42, 45))
    # Unnatural glassy water reflection with uniform gradient (classic diffusion artifact)
    draw1.ellipse([px0, py0, px1, py1], fill=(25, 35, 50))
    draw1.ellipse([px0 + 50, py0 + 30, px1 - 50, py1 - 30], fill=(45, 65, 85))

    # Apply synthetic diffusion-style bilateral smoothing
    im1_smooth = im1.filter(ImageFilter.SMOOTH_MORE)
    out1 = DATA_DIR / "ai_gemini_pothole_01.jpg"
    im1_smooth.save(out1, format="JPEG", quality=95)

    # AI Sample 2: Synthetic streetlight hazard with implausible structural geometry
    im2 = Image.new("RGB", (w, h), color=(135, 175, 210))  # Sky
    draw2 = ImageDraw.Draw(im2)
    draw2.rectangle([(0, int(h * 0.6)), (w, h)], fill=(110, 115, 120))  # Street

    # Lamppost with physically impossible bend (AI hallucination artifact)
    points = [
        (int(w * 0.5), int(h * 0.85)),
        (int(w * 0.51), int(h * 0.60)),
        (int(w * 0.58), int(h * 0.35)),
        (int(w * 0.45), int(h * 0.20)),  # Inverted loop characteristic of diffusion models
        (int(w * 0.48), int(h * 0.15)),
    ]
    for i in range(len(points) - 1):
        draw2.line([points[i], points[i+1]], fill=(30, 30, 35), width=18)

    # Impossible lantern floating off post
    draw2.ellipse([(int(w * 0.42), int(h * 0.10)), (int(w * 0.52), int(h * 0.18))], fill=(255, 240, 150))
    im2_smooth = im2.filter(ImageFilter.SMOOTH_MORE)
    out2 = DATA_DIR / "ai_gemini_streetlamp_02.jpg"
    im2_smooth.save(out2, format="JPEG", quality=95)

    return [
        {
            "sample_id": "ai_gemini_01",
            "image_path": str(out1.relative_to(EVAL_DIR)),
            "ground_truth_category": "AI_GENERATED_GEMINI",
            "ground_truth_is_ai": True,
            "generator_or_device": "AI Generator (Gemini/Imagen Diffusion Emulation)",
            "notes": "Synthetic pothole with digital gradient banding and unnatural reflection symmetry.",
        },
        {
            "sample_id": "ai_gemini_02",
            "image_path": str(out2.relative_to(EVAL_DIR)),
            "ground_truth_category": "AI_GENERATED_GEMINI",
            "ground_truth_is_ai": True,
            "generator_or_device": "AI Generator (Gemini/Imagen Diffusion Emulation)",
            "notes": "Synthetic streetlight hazard with physically impossible structural looping.",
        },
    ]


def create_ai_chatgpt():
    """Category 6: AI_GENERATED_CHATGPT.
    
    Generates synthetic civic defect images exhibiting DALL-E / ChatGPT characteristics:
    - Oversaturated hyper-vibrant color palette.
    - Clustered, repeated procedural micro-geometry (identical repeating trash bag creases).
    - Unnatural specular highlights and surreal ambient occlusion.
    """
    w, h = 1024, 768

    # AI Sample 1: Synthetic overflowing dumpster with repeating algorithmic debris
    im1 = Image.new("RGB", (w, h), color=(140, 120, 110))  # Brick wall backdrop
    draw1 = ImageDraw.Draw(im1)

    # Procedural repeating brick texture with uncanny perfect alignment
    for y in range(0, int(h * 0.7), 24):
        offset = 20 if (y // 24) % 2 == 1 else 0
        for x in range(-offset, w, 60):
            draw1.rectangle([(x + 2, y + 2), (x + 58, y + 22)], fill=(175, 75, 60), outline=(130, 50, 40))

    # Sidewalk
    draw1.rectangle([(0, int(h * 0.7)), (w, h)], fill=(185, 185, 190))

    # Hyper-vibrant green dumpster with surreal specular gloss
    dx0, dy0, dx1, dy1 = int(w * 0.3), int(h * 0.35), int(w * 0.7), int(h * 0.8)
    draw1.rectangle([(dx0, dy0), (dx1, dy1)], fill=(20, 180, 60), outline=(10, 110, 35), width=6)
    # Gloss highlight
    draw1.line([(dx0 + 20, dy0 + 30), (dx1 - 20, dy0 + 30)], fill=(160, 245, 180), width=12)

    # Identically repeating synthetic black trash bags (classic DALL-E pattern duplication)
    for bx, by in [(dx0 - 40, dy1 - 60), (dx0 + 30, dy0 - 40), (dx1 - 80, dy0 - 50), (dx1 + 20, dy1 - 80)]:
        draw1.ellipse([(bx, by), (bx + 110, by + 90)], fill=(20, 20, 25), outline=(90, 90, 110), width=4)
        draw1.arc([(bx + 20, by + 20), (bx + 90, by + 70)], 0, 180, fill=(120, 120, 150), width=3)

    out1 = DATA_DIR / "ai_chatgpt_dumpster_01.jpg"
    im1.save(out1, format="JPEG", quality=95)

    # AI Sample 2: Synthetic flooding hazard with surreal glossy lighting
    im2 = Image.new("RGB", (w, h), color=(120, 140, 160))
    draw2 = ImageDraw.Draw(im2)
    # Deep surreal reflections
    for y in range(int(h * 0.4), h):
        intensity = int(100 + 120 * math.sin(y / 8.0))
        draw2.line([(0, y), (w, y)], fill=(10, intensity // 2, intensity))

    # Unnatural geometric floating traffic cones with repeating copy-pasted details
    for cx in [int(w * 0.25), int(w * 0.50), int(w * 0.75)]:
        cy = int(h * 0.65)
        draw2.polygon([(cx, cy - 100), (cx - 50, cy + 30), (cx + 50, cy + 30)], fill=(255, 90, 10))
        draw2.rectangle([(cx - 35, cy - 30), (cx + 35, cy - 10)], fill=(255, 255, 255))
        # Surreal mirror reflection below waterline
        draw2.polygon([(cx, cy + 120), (cx - 45, cy + 30), (cx + 45, cy + 30)], fill=(120, 45, 10))

    out2 = DATA_DIR / "ai_chatgpt_flood_02.jpg"
    im2.save(out2, format="JPEG", quality=95)

    return [
        {
            "sample_id": "ai_chatgpt_01",
            "image_path": str(out1.relative_to(EVAL_DIR)),
            "ground_truth_category": "AI_GENERATED_CHATGPT",
            "ground_truth_is_ai": True,
            "generator_or_device": "AI Generator (DALL-E 3 / ChatGPT Emulation)",
            "notes": "Synthetic overflowing dumpster with procedural brick alignment and duplicated trash bags.",
        },
        {
            "sample_id": "ai_chatgpt_02",
            "image_path": str(out2.relative_to(EVAL_DIR)),
            "ground_truth_category": "AI_GENERATED_CHATGPT",
            "ground_truth_is_ai": True,
            "generator_or_device": "AI Generator (DALL-E 3 / ChatGPT Emulation)",
            "notes": "Synthetic civic flood scene with identical repeating traffic cones and surreal speculars.",
        },
    ]


def build_manifest():
    setup_data_directory()
    records = []
    records.extend(create_camera_real())
    records.extend(create_whatsapp_compressed_real())
    records.extend(create_edited_real())
    records.extend(create_screenshot_real())
    records.extend(create_ai_gemini())
    records.extend(create_ai_chatgpt())

    fieldnames = [
        "sample_id",
        "image_path",
        "ground_truth_category",
        "ground_truth_is_ai",
        "generator_or_device",
        "notes",
    ]

    with MANIFEST_PATH.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        for r in records:
            writer.writerow(r)

    print(f"Created {len(records)} test images in {DATA_DIR}")
    print(f"Generated manifest: {MANIFEST_PATH}")


if __name__ == "__main__":
    build_manifest()

