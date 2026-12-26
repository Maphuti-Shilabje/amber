"""Amber Core — transport-agnostic knowledge, process, and retrieval services."""

from backend.core.models import (
    KnowledgeInput,
    ProcessStepInput,
    ProcessCreateInput,
    ProcessUpdateInput,
    ProcessSourceInput,
    ImportItem,
    ImportProcess,
    ImportRequest,
)
from backend.core.knowledge import (
    infer_item_type,
    auto_derive_title,
    save_knowledge,
    process_and_index_item,
    get_knowledge,
    list_knowledge,
    delete_knowledge,
    touch_knowledge,
)
from backend.core.processes import (
    create_process,
    append_to_process,
    update_process,
    get_process,
    list_processes,
    remove_process,
    record_process_use,
    link_process_source,
    index_process_embedding,
    list_process_revisions,
    get_process_revision,
    restore_process_revision,
)
from backend.core.retrieval import search_vault
from backend.core.portability import export_vault_data, import_vault_data
from backend.core.documents import ingest_document, index_document_chunks

__all__ = [
    "KnowledgeInput",
    "ProcessStepInput",
    "ProcessCreateInput",
    "ProcessUpdateInput",
    "ProcessSourceInput",
    "ImportItem",
    "ImportProcess",
    "ImportRequest",
    "infer_item_type",
    "auto_derive_title",
    "save_knowledge",
    "process_and_index_item",
    "get_knowledge",
    "list_knowledge",
    "delete_knowledge",
    "touch_knowledge",
    "create_process",
    "append_to_process",
    "update_process",
    "get_process",
    "list_processes",
    "remove_process",
    "record_process_use",
    "link_process_source",
    "index_process_embedding",
    "list_process_revisions",
    "get_process_revision",
    "restore_process_revision",
    "search_vault",
    "export_vault_data",
    "import_vault_data",
]
