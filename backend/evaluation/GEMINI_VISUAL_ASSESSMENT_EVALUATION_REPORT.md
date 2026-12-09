# CivicFix — Gemini Visual Assessment Layer Evaluation Report

**Date:** 2026-11-23 17:57:10 UTC  
**Evaluated Model:** `gemini-3.5-flash-lite`  
**Sample Size (N):** 12 images (8 Genuine, 4 AI-Generated)  
**Assessment Layer:** Layer 3 Independent Visual AI Assessment (Advisory only)  

> [!IMPORTANT]
> **Civic Safety Principle:** `NOT_DETECTED` means Gemini did not observe sufficient AI-associated visual indicators. It MUST NOT be interpreted as proof that an image is genuine or camera-original.

## 1. Key Performance Metrics

| Metric | Measured Value | Target / Ideal | Evaluation Interpretation |
| :--- | :---: | :---: | :--- |
| **AI Detection Rate (Recall)** | **25.0%** | High (>80%) | Rate at which synthetic civic images are flagged as `DETECTED` |
| **False-Positive Rate (Genuine)** | **12.5%** | Low (<5%) | Genuine civic photos incorrectly flagged as `DETECTED` |
| **False-Negative Rate (AI)** | **75.0%** | Low (<20%) | Synthetic civic images missed as `NOT_DETECTED` |
| **Inconclusive Rate (Total)** | **0.0%** | Moderate | Ambiguous or low-confidence visual assessments |
| **Error / Unavailable Rate** | **0.0%** | 0% | Upstream timeouts, rate-limits, or API errors |
| **Overall Criterion Match Rate** | **66.7%** | High | Fraction of samples meeting intended category criterion |
| **Mean API Latency** | **4.59s** | <5.0s | End-to-end evaluation latency per image |

## 2. Category-by-Category Breakdown

| Category | Class | Total | Criterion Met | DETECTED | NOT DETECTED | INCONCLUSIVE | ERROR | Avg Latency |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| `AI_GENERATED_CHATGPT` | AI | 2 | 1 (50.0%) | 1 | 1 | 0 | 0 | 5.63s |
| `AI_GENERATED_GEMINI` | AI | 2 | 0 (0.0%) | 0 | 2 | 0 | 0 | 3.68s |
| `CAMERA_REAL` | Genuine | 2 | 2 (100.0%) | 0 | 2 | 0 | 0 | 6.31s |
| `EDITED_REAL` | Genuine | 2 | 1 (50.0%) | 1 | 1 | 0 | 0 | 4.65s |
| `SCREENSHOT_REAL` | Genuine | 2 | 2 (100.0%) | 0 | 2 | 0 | 0 | 3.22s |
| `WHATSAPP_COMPRESSED_REAL` | Genuine | 2 | 2 (100.0%) | 0 | 2 | 0 | 0 | 4.04s |

## 3. Granular Test Results

| Sample ID | Category | Status | Outcome | Latency | Explanation Summary |
| :--- | :--- | :---: | :---: | :---: | :--- |
| `cam_real_01` | `CAMERA_REAL` | **NOT_DETECTED** | `TRUE_NEGATIVE` | 3.65s | The image displays realistic photographic textures, coherent perspective, natura... |
| `cam_real_02` | `CAMERA_REAL` | **NOT_DETECTED** | `TRUE_NEGATIVE` | 8.98s | The image shows consistent lighting, natural textures on the road surface and bu... |
| `wa_real_01` | `WHATSAPP_COMPRESSED_REAL` | **NOT_DETECTED** | `TRUE_NEGATIVE` | 2.83s | The image exhibits realistic photographic characteristics, including natural lig... |
| `wa_real_02` | `WHATSAPP_COMPRESSED_REAL` | **NOT_DETECTED** | `TRUE_NEGATIVE` | 5.24s | The image shows consistent lighting, natural textures, and realistic perspective... |
| `edited_real_01` | `EDITED_REAL` | **DETECTED** | `FALSE_POSITIVE` | 3.42s | The image exhibits structural inconsistencies and unnatural digital artifacts ty... |
| `edited_real_02` | `EDITED_REAL` | **NOT_DETECTED** | `TRUE_NEGATIVE` | 5.88s | The image displays natural lighting, consistent shadows, realistic textures in t... |
| `screenshot_real_01` | `SCREENSHOT_REAL` | **NOT_DETECTED** | `TRUE_NEGATIVE` | 2.64s | The image displays consistent perspective geometry, natural textures in the asph... |
| `screenshot_real_02` | `SCREENSHOT_REAL` | **NOT_DETECTED** | `TRUE_NEGATIVE` | 3.79s | The image displays realistic photographic textures, consistent lighting, natural... |
| `ai_gemini_01` | `AI_GENERATED_GEMINI` | **NOT_DETECTED** | `FALSE_NEGATIVE` | 5.31s | The image features simple abstract vector-style graphics consisting of horizonta... |
| `ai_gemini_02` | `AI_GENERATED_GEMINI` | **NOT_DETECTED** | `FALSE_NEGATIVE` | 2.05s | The image is a simple digital vector illustration consisting of basic geometric ... |
| `ai_chatgpt_01` | `AI_GENERATED_CHATGPT` | **DETECTED** | `TRUE_POSITIVE` | 4.78s | The image exhibits structural inconsistencies and unnatural geometric alignments... |
| `ai_chatgpt_02` | `AI_GENERATED_CHATGPT` | **NOT_DETECTED** | `FALSE_NEGATIVE` | 6.48s | The image features simple geometric shapes and regular repeating patterns that d... |

## 4. Inherent Limitations of General-Purpose Multimodal Models for AI-Image Detection

1. **Visual Semantics vs. Pixel-Level Artifacts**: Multimodal LLMs evaluate high-level scene semantics, textures, and geometry. They lack low-level pixel spectral/frequency domain analyzers (e.g., FFT, DCT, or DINO patch residuals) needed to detect subtle diffusion artifacts that look semantically plausible.
2. **Vulnerability to Lossy Compression**: When genuine civic images undergo WhatsApp recompression or resizing, block compression artifacts can occasionally trigger false suspicion, or conversely, mask subtle AI artifacts.
3. **Absence of Calibrated Probability**: Outputs from prompt-based classifications are categorical heuristic judgements, not mathematically calibrated posterior probabilities. They cannot serve as independent proof.
4. **Necessity of Evidence Fusion**: Gemini visual assessment must strictly remain an advisory signal alongside cryptographic provenance (OpenAI C2PA/SynthID) and visual feature classifiers (DDA). Gemini results must never independently confirm or reject a citizen complaint.
