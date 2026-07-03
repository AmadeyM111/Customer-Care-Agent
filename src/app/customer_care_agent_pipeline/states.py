from uuid import UUID
from typing import Optional, Any
from typing_extensions import NotRequired
from langgraph.graph import MessagesState

class AgentState(MessagesState):
    # input data
    # messages: Annotated[list[AnyMessage], add_messages] - in parent class
    documents: list[Any]

# fields that control the entire process
    question: str

    # query classification
    classification_category: str
    end: NotRequired[bool]

    # POA
    upload_file: bytes

    # generate sub queries
    sub_queries: list[str]

    # search results
    search_results: dict[str, list[dict[str, str]]]
    docs: list[dict[str, str]]
    # final result
    context: str
    # new fields for АС ПО interface
    reasoning: Optional[str]
    justification: Optional[str]
    # +++++++++++++++++++++++++++
    final_answer: str

    # For logging
    task_id: UUID

    # for OCR
    powers: list[str]
    principles: str
    page_number: str
    pages: list[str]
    pages_classes: list[str]
    document: str
    attention_note: NotRequired[str]
    ocr_route: NotRequired[str]
