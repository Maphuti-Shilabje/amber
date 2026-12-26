from typing import Optional, List, Dict, Any
from pydantic import BaseModel, Field, field_validator


class KnowledgeInput(BaseModel):
    id: Optional[str] = None
    type: Optional[str] = Field(
        None,
        description="command | snippet | bookmark | highlight | ai_chat | note | document | conversation",
    )
    title: Optional[str] = Field(None, description="Title or summary (auto-generated if omitted)")
    payload: str = Field(..., min_length=1, description="Actionable command, code snippet, URL, or clipped text")
    context: Optional[str] = Field(None, description="Directory, environment, OS, or extra context")
    source_url: Optional[str] = Field(None, description="Original source link")
    notes: Optional[str] = Field(None, description="Additional explanation or details")
    tags: Optional[str] = Field(None, description="Comma-separated tags")
    raw_content: Optional[str] = Field(None, description="Full scraped/raw text content")
    auto_scrape: Optional[bool] = Field(True, description="Automatically fetch and clean source_url text")

    @field_validator("payload")
    @classmethod
    def payload_must_not_be_blank(cls, v: str) -> str:
        if not v or not v.strip():
            raise ValueError("payload must not be empty")
        return v


class ProcessStepInput(BaseModel):
    id: Optional[str] = None
    title: Optional[str] = Field(None, description="Optional short step heading")
    instruction: str = Field(..., min_length=1, description="Human-readable step instruction")
    command: Optional[str] = Field(None, description="Exact copyable shell command or code snippet")
    expected_result: Optional[str] = Field(None, description="Expected output or state indicating success")
    warning: Optional[str] = Field(None, description="Safety warning or caveat for this step")
    validation: Optional[str] = Field(None, description="How to verify the step succeeded")
    recovery: Optional[str] = Field(None, description="Rollback or troubleshooting guidance")

    @field_validator("instruction")
    @classmethod
    def instruction_must_not_be_blank(cls, v: str) -> str:
        if not v or not v.strip():
            raise ValueError("step instruction must not be empty")
        return v.strip()


class ProcessSourceInput(BaseModel):
    item_id: str = Field(..., min_length=1, description="Existing knowledge item ID")
    relationship: str = Field("derived_from", description="derived_from | reference | troubleshooting")
    excerpt: Optional[str] = Field(None, description="Optional relevant quote or note from the source")


class ProcessCreateInput(BaseModel):
    id: Optional[str] = None
    title: str = Field(..., min_length=1, description="Process title")
    objective: str = Field(..., min_length=1, description="Specific technical objective this process accomplishes")
    steps: List[ProcessStepInput] = Field(..., min_length=1, description="Ordered instructions")
    description: Optional[str] = None
    prerequisites: Optional[List[str]] = None
    environment: Optional[str] = None
    warnings: Optional[List[str]] = None
    tags: Optional[str] = None
    category: Optional[str] = None
    source_item_ids: Optional[List[str]] = Field(
        None, description="Optional list of existing knowledge item IDs to link as sources"
    )
    sources: Optional[List[ProcessSourceInput]] = Field(
        None, description="Optional structured source links with relationship and excerpt"
    )

    @field_validator("title", "objective")
    @classmethod
    def non_empty_trimmed(cls, v: str) -> str:
        if not v or not v.strip():
            raise ValueError("field must not be empty")
        return v.strip()


class ProcessUpdateInput(BaseModel):
    title: Optional[str] = None
    objective: Optional[str] = None
    description: Optional[str] = None
    prerequisites: Optional[List[str]] = None
    environment: Optional[str] = None
    warnings: Optional[List[str]] = None
    tags: Optional[str] = None
    category: Optional[str] = None
    steps: Optional[List[ProcessStepInput]] = Field(
        None, description="If provided with replace_steps=True replaces all steps; otherwise appends"
    )
    replace_steps: bool = False
    source_item_ids: Optional[List[str]] = None
    sources: Optional[List[ProcessSourceInput]] = None
    change_note: Optional[str] = Field(None, description="Optional revision summary")


class ImportItem(BaseModel):
    id: Optional[str] = None
    type: str = "note"
    title: str
    payload: str
    context: Optional[str] = None
    source_url: Optional[str] = None
    notes: Optional[str] = None
    tags: Optional[str] = None
    raw_content: Optional[str] = None
    created_at: Optional[int] = None
    last_used_at: Optional[int] = None
    use_count: Optional[int] = 0


class ImportRevision(BaseModel):
    version: int
    change_note: Optional[str] = None
    created_at: Optional[int] = None
    snapshot: Dict[str, Any]


class ImportProcess(BaseModel):
    id: Optional[str] = None
    title: str
    objective: str
    description: Optional[str] = None
    prerequisites: Optional[List[str]] = None
    environment: Optional[str] = None
    warnings: Optional[List[str]] = None
    tags: Optional[str] = None
    category: Optional[str] = None
    version: Optional[int] = 1
    use_count: Optional[int] = 0
    created_at: Optional[int] = None
    updated_at: Optional[int] = None
    last_used_at: Optional[int] = None
    steps: List[ProcessStepInput] = Field(default_factory=list)
    sources: List[ProcessSourceInput] = Field(default_factory=list)
    revisions: List[ImportRevision] = Field(default_factory=list)


class ImportRequest(BaseModel):
    version: Optional[int] = 1
    items: List[ImportItem] = Field(default_factory=list)
    processes: List[ImportProcess] = Field(default_factory=list)


class DocumentImportInput(BaseModel):
    file_path: Optional[str] = Field(None, description="Local path to .md, .txt, or .pdf document")
    filename: Optional[str] = Field(None, description="Original filename when uploading content directly")
    content_text: Optional[str] = Field(None, description="Plain UTF-8 document text")
    content_base64: Optional[str] = Field(None, description="Base64-encoded document bytes (e.g. PDF upload)")
    title: Optional[str] = Field(None, description="Optional title override")
    tags: Optional[str] = Field(None, description="Optional comma-separated tags")
    notes: Optional[str] = Field(None, description="Optional notes")
    max_chunk_chars: int = Field(1200, ge=200, le=8000)
