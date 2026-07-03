from datetime import datetime
from typing import List, Optional
from uuid import UUID

from pydantic import BaseModel


class Detector(BaseModel):
    enabled: bool = True
    model_parameters: Optional[dict] = None


class Recognizers(BaseModel):
    enabled: bool = True
    model_parameters: Optional[dict] = None


class HandRecognizers(BaseModel):
    enabled: bool = False
    model_parameters: Optional[dict] = None


class RuntimeConfiguration(BaseModel):
    data_preprocessor: bool = False
    detector: Detector
    recognizers: Recognizers
    layout_analyzer: bool = True
    box_rectifier: bool = True
    page_dewarper: bool = True
    text_postprocessor: bool = True
    box_merger: bool = True
    box_splitter: bool = True
    hand_recognizers: HandRecognizers
    box_rotator: bool = False
    line_rotator: bool = False
    style_classifier: bool = False
    page_rectifier: bool = True
    table_detector: bool = True
    table_parser: bool = True
    se_detector: bool = True
    box_fitter: bool = False
    barcode_recognizer: bool = True


class MsgProperties(BaseModel):
    random: str = "value"


class PredictParams(BaseModel):
    method: str = "images_to_text"
    msgProperties: MsgProperties
    # runtime_configuration: RuntimeConfiguration


class Request(BaseModel):
    scenarioId: str
    predictParams: PredictParams


class ResultModelOCRPage(BaseModel):
    type: Optional[str] = None
    idx: Optional[str] = None
    text: str
    page_angle: Optional[float] = None
    angle: Optional[float] = None
    scale: Optional[int] = None
    channels: Optional[int] = None
    # dpi: Optional[int] = None
    height: Optional[int] = None
    width: Optional[int] = None
    page_idx: Optional[int] = None


class ResultModelOCR(BaseModel):
    pages: List[ResultModelOCRPage]


class BaseOCRResult(BaseModel):
    msgId: str
    workId: UUID
    msgTm: datetime
    #modelExecutionTime: str


class OCRResultData(BaseOCRResult):
    modelOCR: ResultModelOCR


class OCRResultError(BaseOCRResult):
    error: str
    stack_trace: str


class OCRResultInfo(BaseModel):
    workId: UUID
    isSuccessful: bool
    errorMessage: Optional[str] = None


class OCRResultResponse(BaseModel):
    workId: Optional[UUID] = None
    isSuccess: bool
    errorMessage: Optional[str] = None
