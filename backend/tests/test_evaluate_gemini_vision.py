"""Unit tests for the Gemini Visual Assessment Evaluation Harness."""

import csv
import io
import json
import unittest.mock as mock
from pathlib import Path

import pytest
from PIL import Image

from app.vision.authenticity.gemini.client import GeminiAuthenticityClient
from app.vision.authenticity.gemini.schemas import GeminiCheckResponse, GeminiStatus
from scripts.evaluate_gemini_vision import (
    CATEGORIES_AI,
    CATEGORIES_GENUINE,
    OUTCOME_ERROR,
    OUTCOME_FALSE_NEGATIVE,
    OUTCOME_FALSE_POSITIVE,
    OUTCOME_INCONCLUSIVE,
    OUTCOME_TRUE_NEGATIVE,
    OUTCOME_TRUE_POSITIVE,
    SUPPORTED_CATEGORIES,
    EvaluationRecord,
    compute_metrics,
    evaluate_single_sample,
    generate_markdown_report,
    load_manifest_records,
    write_results_csv,
    write_summary_json,
)


def make_dummy_image_bytes(color="red", size=(50, 50)) -> bytes:
    buf = io.BytesIO()
    img = Image.new("RGB", size, color=color)
    img.save(buf, format="JPEG")
    return buf.getvalue()


class MockGeminiClient:
    """Mock Gemini client with controlled responses."""

    def __init__(self, status: GeminiStatus, explanation: str = "Test explanation", error_code: str = None):
        self.status = status
        self.explanation = explanation
        self.error_code = error_code
        self.model_name = "gemini-3.5-flash-lite"
        self.is_configured = True

    def assess_image_bytes(self, image_bytes: bytes, **kwargs) -> GeminiCheckResponse:
        return GeminiCheckResponse(
            provider="gemini",
            status=self.status,
            assessment_type="VISUAL_AI_ASSESSMENT",
            model=self.model_name,
            explanation=self.explanation,
            error_code=self.error_code,
            checked_at="2026-11-23T12:00:00Z",
        )


def test_evaluate_single_sample_ai_detected():
    """AI image correctly identified as DETECTED -> TRUE_POSITIVE."""
    mock_client = MockGeminiClient(status=GeminiStatus.DETECTED, explanation="AI visual patterns observed")
    img_bytes = make_dummy_image_bytes()

    record = evaluate_single_sample(
        client=mock_client,
        image_bytes=img_bytes,
        sample_id="ai_01",
        image_path="/dummy/path.jpg",
        category="AI_GENERATED_GEMINI",
    )

    assert record.test_image_id == "ai_01"
    assert record.ground_truth_category == "AI_GENERATED_GEMINI"
    assert record.ground_truth_is_ai is True
    assert record.gemini_status == "DETECTED"
    assert record.outcome_type == OUTCOME_TRUE_POSITIVE
    assert record.matches_criterion is True
    assert record.error_code is None


def test_evaluate_single_sample_genuine_not_detected():
    """Genuine image correctly identified as NOT_DETECTED -> TRUE_NEGATIVE."""
    mock_client = MockGeminiClient(status=GeminiStatus.NOT_DETECTED, explanation="No AI visual patterns observed")
    img_bytes = make_dummy_image_bytes()

    record = evaluate_single_sample(
        client=mock_client,
        image_bytes=img_bytes,
        sample_id="real_01",
        image_path="/dummy/real.jpg",
        category="CAMERA_REAL",
    )

    assert record.test_image_id == "real_01"
    assert record.ground_truth_category == "CAMERA_REAL"
    assert record.ground_truth_is_ai is False
    assert record.gemini_status == "NOT_DETECTED"
    assert record.outcome_type == OUTCOME_TRUE_NEGATIVE
    assert record.matches_criterion is True


def test_evaluate_single_sample_genuine_false_positive():
    """Genuine image falsely flagged as DETECTED -> FALSE_POSITIVE."""
    mock_client = MockGeminiClient(status=GeminiStatus.DETECTED, explanation="Suspected AI patterns")
    img_bytes = make_dummy_image_bytes()

    record = evaluate_single_sample(
        client=mock_client,
        image_bytes=img_bytes,
        sample_id="wa_01",
        image_path="/dummy/wa.jpg",
        category="WHATSAPP_COMPRESSED_REAL",
    )

    assert record.outcome_type == OUTCOME_FALSE_POSITIVE
    assert record.matches_criterion is False


def test_evaluate_single_sample_ai_false_negative():
    """AI image missed as NOT_DETECTED -> FALSE_NEGATIVE."""
    mock_client = MockGeminiClient(status=GeminiStatus.NOT_DETECTED, explanation="Looks realistic")
    img_bytes = make_dummy_image_bytes()

    record = evaluate_single_sample(
        client=mock_client,
        image_bytes=img_bytes,
        sample_id="ai_02",
        image_path="/dummy/ai2.jpg",
        category="AI_GENERATED_CHATGPT",
    )

    assert record.outcome_type == OUTCOME_FALSE_NEGATIVE
    assert record.matches_criterion is False


def test_evaluate_single_sample_inconclusive():
    """Inconclusive result on any image -> INCONCLUSIVE."""
    mock_client = MockGeminiClient(status=GeminiStatus.INCONCLUSIVE, explanation="Ambiguous visual details")
    img_bytes = make_dummy_image_bytes()

    record = evaluate_single_sample(
        client=mock_client,
        image_bytes=img_bytes,
        sample_id="edited_01",
        image_path="/dummy/edited.jpg",
        category="EDITED_REAL",
    )

    assert record.outcome_type == OUTCOME_INCONCLUSIVE
    assert record.matches_criterion is False


def test_evaluate_single_sample_error():
    """Provider error / unavailable -> ERROR."""
    mock_client = MockGeminiClient(
        status=GeminiStatus.UNAVAILABLE,
        explanation="Provider overloaded",
        error_code="PROVIDER_OVERLOADED",
    )
    img_bytes = make_dummy_image_bytes()

    record = evaluate_single_sample(
        client=mock_client,
        image_bytes=img_bytes,
        sample_id="cam_02",
        image_path="/dummy/cam2.jpg",
        category="CAMERA_REAL",
    )

    assert record.outcome_type == OUTCOME_ERROR
    assert record.matches_criterion is False
    assert record.error_code == "PROVIDER_OVERLOADED"


def test_evaluate_unsupported_category():
    """Unsupported ground-truth category raises ValueError."""
    mock_client = MockGeminiClient(status=GeminiStatus.NOT_DETECTED)
    img_bytes = make_dummy_image_bytes()

    with pytest.raises(ValueError, match="Unsupported category"):
        evaluate_single_sample(
            client=mock_client,
            image_bytes=img_bytes,
            sample_id="bad_01",
            image_path="/dummy/bad.jpg",
            category="UNKNOWN_CATEGORY",
        )


def test_compute_metrics_calculations():
    """Compute aggregate statistical metrics across mixed dataset."""
    records = [
        # Genuine: 2 TN, 1 FP, 1 INC
        EvaluationRecord("r1", "/r1", "hash1", "CAMERA_REAL", False, "NOT_DETECTED", "exp", "gemini", None, 1.2, True, OUTCOME_TRUE_NEGATIVE, "iso"),
        EvaluationRecord("r2", "/r2", "hash2", "CAMERA_REAL", False, "NOT_DETECTED", "exp", "gemini", None, 1.0, True, OUTCOME_TRUE_NEGATIVE, "iso"),
        EvaluationRecord("r3", "/r3", "hash3", "WHATSAPP_COMPRESSED_REAL", False, "DETECTED", "exp", "gemini", None, 1.5, False, OUTCOME_FALSE_POSITIVE, "iso"),
        EvaluationRecord("r4", "/r4", "hash4", "EDITED_REAL", False, "INCONCLUSIVE", "exp", "gemini", None, 1.1, False, OUTCOME_INCONCLUSIVE, "iso"),
        # AI: 2 TP, 1 FN, 1 ERR
        EvaluationRecord("a1", "/a1", "hash5", "AI_GENERATED_GEMINI", True, "DETECTED", "exp", "gemini", None, 2.0, True, OUTCOME_TRUE_POSITIVE, "iso"),
        EvaluationRecord("a2", "/a2", "hash6", "AI_GENERATED_GEMINI", True, "DETECTED", "exp", "gemini", None, 1.8, True, OUTCOME_TRUE_POSITIVE, "iso"),
        EvaluationRecord("a3", "/a3", "hash7", "AI_GENERATED_CHATGPT", True, "NOT_DETECTED", "exp", "gemini", None, 2.2, False, OUTCOME_FALSE_NEGATIVE, "iso"),
        EvaluationRecord("a4", "/a4", "hash8", "AI_GENERATED_CHATGPT", True, "UNAVAILABLE", "exp", "gemini", "PROVIDER_OVERLOADED", 1.0, False, OUTCOME_ERROR, "iso"),
    ]

    metrics = compute_metrics(records)

    assert metrics.total_samples == 8
    assert metrics.total_genuine == 4
    assert metrics.total_ai == 4

    # AI Detection Rate: TP / Total AI = 2 / 4 = 0.5
    assert metrics.ai_detection_rate == 0.5

    # FPR on Genuine: FP / Total Genuine = 1 / 4 = 0.25
    assert metrics.false_positive_rate == 0.25

    # FNR on AI: FN / Total AI = 1 / 4 = 0.25
    assert metrics.false_negative_rate == 0.25

    # Inconclusive Rate Total: 1 / 8 = 0.125
    assert metrics.inconclusive_rate_total == 0.125

    # Error Rate: 1 / 8 = 0.125
    assert metrics.error_rate == 0.125

    # Overall criterion match rate: (2 TP + 2 TN) / 8 = 4 / 8 = 0.5
    assert metrics.overall_criterion_match_rate == 0.5

    # Per-category check
    cam_m = metrics.per_category["CAMERA_REAL"]
    assert cam_m.total_count == 2
    assert cam_m.matches_criterion_count == 2
    assert cam_m.criterion_match_rate == 1.0


def test_serialization_and_report_generation(tmp_path: Path):
    """Test saving CSV, JSON and generating Markdown report."""
    records = [
        EvaluationRecord("r1", "/r1", "hash1", "CAMERA_REAL", False, "NOT_DETECTED", "exp", "gemini-3.5-flash-lite", None, 1.2, True, OUTCOME_TRUE_NEGATIVE, "iso"),
        EvaluationRecord("a1", "/a1", "hash2", "AI_GENERATED_GEMINI", True, "DETECTED", "exp", "gemini-3.5-flash-lite", None, 1.5, True, OUTCOME_TRUE_POSITIVE, "iso"),
    ]
    metrics = compute_metrics(records)

    csv_path = tmp_path / "results.csv"
    json_path = tmp_path / "results.json"

    write_results_csv(records, csv_path)
    write_summary_json(metrics, records, json_path)

    assert csv_path.is_file()
    assert json_path.is_file()

    # Verify CSV content
    with csv_path.open("r", encoding="utf-8") as f:
        reader = list(csv.DictReader(f))
        assert len(reader) == 2
        assert reader[0]["test_image_id"] == "r1"
        assert reader[0]["outcome_type"] == "TRUE_NEGATIVE"

    # Verify JSON content
    with json_path.open("r", encoding="utf-8") as f:
        data = json.load(f)
        assert data["summary"]["total_samples"] == 2
        assert len(data["records"]) == 2

    # Verify Markdown report
    report_text = generate_markdown_report(metrics, records, "gemini-3.5-flash-lite")
    assert "# CivicFix — Gemini Visual Assessment Layer Evaluation Report" in report_text
    assert "**Sample Size (N):** 2" in report_text
    assert "AI Detection Rate" in report_text
