"""Docling standard pipeline. Models stay local after the first download."""
import importlib.metadata
import json
import os
import time
from pathlib import Path

from config import PARSE_FORMAT_VERSION, Settings
from pipeline.models import ParsedDocument
from pipeline.storage import atomic_json, file_hash
from pipeline.telemetry import parsing_warnings


class PdfParser:
    def __init__(self, settings: Settings, output: Path):
        self.settings, self.output = settings, output
        self.converter = None
        self._fingerprint = None

    def prepare(self):
        start = time.perf_counter()
        if self._fingerprint is not None:
            return self._fingerprint, {"model_preparation_s": 0.0}
        # Model downloads are public and do not send PDF content to a service.
        os.environ.setdefault("HF_HOME", str(self.output / "models" / "huggingface"))
        os.environ.setdefault("HF_HUB_DISABLE_XET", "1")
        versions = {name: importlib.metadata.version(name) for name in (
            "docling", "docling-core", "docling-parse", "docling-ibm-models",
            "rapidocr", "onnxruntime", "torch", "transformers", "pypdfium2")}
        self.assets = self.output / "models" / f"docling-{versions['docling']}"
        ready = self.assets / "assets-ready.json"
        selection = {"docling": versions["docling"], "ocr": self.settings.ocr_language}
        try:
            stored = json.loads(ready.read_text()) if ready.exists() else {}
        except (ValueError, OSError):
            stored = {}
        def model_files():
            return {str(p.relative_to(self.assets)): file_hash(p)
                    for p in sorted(self.assets.rglob("*"))
                    if p.is_file() and ".cache" not in p.parts and p != ready}
        current = model_files()
        verified = (stored.get("selection") == selection
                    and bool(stored.get("artifacts")) and stored["artifacts"] == current)
        if not verified:
            from docling.utils.model_downloader import download_models
            download_models(output_dir=self.assets, with_layout=True,
                            with_tableformer=True, with_code_formula=False,
                            with_picture_classifier=False, with_rapidocr=True,
                            rapidocr_models=[f"onnxruntime:{self.settings.ocr_language}"],
                            force=bool(stored.get("artifacts")), progress=True)
        # Fingerprint actual downloaded weights/configs, not a moving model alias.
        artifacts = current if verified else model_files()
        if not artifacts:
            raise RuntimeError("No model artifacts available after model preparation")
        atomic_json(ready, {"selection": selection, "artifacts": artifacts})
        self._fingerprint = {
            "format_version": PARSE_FORMAT_VERSION, "packages": versions,
            "settings": self.settings.parse_settings(), "model_artifacts": artifacts,
        }
        return self._fingerprint, {"model_preparation_s": time.perf_counter() - start}

    def parse(self, path: Path):
        from docling.datamodel.base_models import InputFormat
        from docling.datamodel.pipeline_options import (
            PdfPipelineOptions, RapidOcrOptions, TableFormerMode, OcrMode)
        from docling.datamodel.accelerator_options import AcceleratorOptions
        from docling.document_converter import DocumentConverter, PdfFormatOption

        initialization = time.perf_counter()
        if self.converter is None:
            options = PdfPipelineOptions(artifacts_path=self.assets)
            options.do_ocr = True
            options.ocr_options = RapidOcrOptions(
                backend="onnxruntime", lang=[self.settings.ocr_language],
                mode=OcrMode.FULL_PAGE if self.settings.force_full_page_ocr else OcrMode.DEFAULT)
            options.do_table_structure = True
            options.table_structure_options.mode = TableFormerMode(self.settings.table_mode)
            options.table_structure_options.do_cell_matching = self.settings.do_cell_matching
            options.accelerator_options = AcceleratorOptions(
                device=self.settings.device, num_threads=self.settings.num_threads)
            options.enable_remote_services = False
            self.converter = DocumentConverter(format_options={
                InputFormat.PDF: PdfFormatOption(pipeline_options=options)})
            self.converter.initialize_pipeline(InputFormat.PDF)
        initialization = time.perf_counter() - initialization
        start = time.perf_counter()
        with parsing_warnings() as library_warnings:
            result = self.converter.convert(path, raises_on_error=False)
        status = result.status.value
        warnings = [str(e) for e in result.errors] + library_warnings
        if status != "success":
            warnings.append(f"Docling conversion status: {status}; this parse is not reusable")
        return ParsedDocument(result.document, warnings, {
            "model_initialization_s": initialization,
            "conversion_s": time.perf_counter() - start,
        }, status)


def load_document(path: Path):
    from docling_core.types.doc import DoclingDocument
    return DoclingDocument.model_validate_json(path.read_text())
