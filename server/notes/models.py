from typing import Dict, List, Optional

from pydantic import Field
from pydantic.functional_validators import AfterValidator
from typing_extensions import Annotated

from helpers import (
    CustomBaseModel,
    normalize_folder_path,
    normalize_note_title,
    strip_whitespace,
)


class NoteBase(CustomBaseModel):
    title: str


class NoteCreate(CustomBaseModel):
    title: Annotated[
        str,
        AfterValidator(strip_whitespace),
        AfterValidator(normalize_note_title),
    ]
    content: Optional[str] = Field(None)


class Note(CustomBaseModel):
    title: str
    content: Optional[str] = Field(None)
    last_modified: float


class NoteUpdate(CustomBaseModel):
    new_title: Optional[
        Annotated[
            str,
            AfterValidator(strip_whitespace),
            AfterValidator(normalize_note_title),
        ]
    ] = Field(None)
    new_content: Optional[str] = Field(None)


class SearchResult(CustomBaseModel):
    title: str
    last_modified: float

    score: Optional[float] = Field(None)
    title_highlights: Optional[str] = Field(None)
    content_highlights: Optional[str] = Field(None)
    tag_matches: Optional[List[str]] = Field(None)


class Folder(CustomBaseModel):
    path: str


class FolderCreate(CustomBaseModel):
    path: Annotated[
        str,
        AfterValidator(strip_whitespace),
        AfterValidator(normalize_folder_path),
    ]


class FolderUpdate(CustomBaseModel):
    new_path: Annotated[
        str,
        AfterValidator(strip_whitespace),
        AfterValidator(normalize_folder_path),
    ]


class SidebarNote(CustomBaseModel):
    title: str
    name: str
    last_modified: float


class SidebarFolder(CustomBaseModel):
    path: str
    name: str
    folders: List["SidebarFolder"] = Field(default_factory=list)
    notes: List[SidebarNote] = Field(default_factory=list)


class SidebarTree(CustomBaseModel):
    folders: List[SidebarFolder] = Field(default_factory=list)
    notes: List[SidebarNote] = Field(default_factory=list)


class SidebarOrderEntry(CustomBaseModel):
    folders: List[str] = Field(default_factory=list)
    notes: List[str] = Field(default_factory=list)


class SidebarOrder(CustomBaseModel):
    order: Dict[str, SidebarOrderEntry] = Field(default_factory=dict)


SidebarFolder.model_rebuild()
