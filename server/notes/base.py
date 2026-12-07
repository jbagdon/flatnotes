from abc import ABC, abstractmethod
from typing import Literal

from .models import (
    Note,
    NoteCreate,
    NoteUpdate,
    SearchResult,
    SidebarOrder,
    SidebarTree,
)


class FolderNotEmptyError(Exception):
    """Raised when a folder is deleted without recursive=True."""


class BaseNotes(ABC):
    @abstractmethod
    def create(self, data: NoteCreate) -> Note:
        """Create a new note."""
        pass

    @abstractmethod
    def get(self, title: str) -> Note:
        """Get a specific note."""
        pass

    @abstractmethod
    def update(self, title: str, new_data: NoteUpdate) -> Note:
        """Update a specific note."""
        pass

    @abstractmethod
    def delete(self, title: str) -> None:
        """Delete a specific note.""" ""
        pass

    @abstractmethod
    def search(
        self,
        term: str,
        sort: Literal["score", "title", "last_modified"] = "score",
        order: Literal["asc", "desc"] = "desc",
        limit: int = None,
    ) -> list[SearchResult]:
        """Search for notes."""
        pass

    @abstractmethod
    def get_tags(self) -> list[str]:
        """Get a list of all indexed tags."""
        pass

    @abstractmethod
    def get_sidebar(self) -> SidebarTree:
        """Return the folder tree with notes in display order."""
        pass

    @abstractmethod
    def create_folder(self, path: str) -> None:
        """Create a folder, including missing parent folders."""
        pass

    @abstractmethod
    def rename_folder(self, path: str, new_path: str) -> None:
        """Rename or move a folder and everything inside it."""
        pass

    @abstractmethod
    def delete_folder(self, path: str, recursive: bool = False) -> None:
        """Delete a folder. Non-empty folders require recursive=True."""
        pass

    @abstractmethod
    def set_sidebar_order(self, order: SidebarOrder) -> None:
        """Persist the display order of folders and notes."""
        pass
