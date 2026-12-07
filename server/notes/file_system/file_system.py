import json
import os
import re
import shutil
import time
from datetime import datetime
from typing import List, Literal, Set, Tuple

import whoosh
from whoosh import writing
from whoosh.analysis import CharsetFilter, StemmingAnalyzer
from whoosh.fields import DATETIME, ID, KEYWORD, TEXT, SchemaClass
from whoosh.highlight import ContextFragmenter, WholeFragmenter
from whoosh.index import Index, LockError
from whoosh.qparser import MultifieldParser
from whoosh.qparser.dateparse import DateParserPlugin
from whoosh.query import Every
from whoosh.searching import Hit
from whoosh.support.charset import accent_map

from helpers import (
    get_env,
    normalize_folder_path,
    normalize_note_title,
)
from logger import logger

from ..base import BaseNotes, FolderNotEmptyError
from ..models import (
    Note,
    NoteCreate,
    NoteUpdate,
    SearchResult,
    SidebarFolder,
    SidebarNote,
    SidebarOrder,
    SidebarTree,
)

MARKDOWN_EXT = ".md"
INDEX_SCHEMA_VERSION = "6"
SIDEBAR_ORDER_FILE = "sidebar.json"
RESERVED_DIR_NAMES = {"attachments"}

StemmingFoldingAnalyzer = StemmingAnalyzer() | CharsetFilter(accent_map)


class IndexSchema(SchemaClass):
    filename = ID(unique=True, stored=True)
    last_modified = DATETIME(stored=True, sortable=True)
    title = TEXT(
        field_boost=2.0, analyzer=StemmingFoldingAnalyzer, sortable=True
    )
    content = TEXT(analyzer=StemmingFoldingAnalyzer)
    tags = KEYWORD(lowercase=True, field_boost=2.0)


class FileSystemNotes(BaseNotes):
    CODEBLOCK_RE = re.compile(r"`{1,3}.*?`{1,3}", re.DOTALL)
    TAGS_WITH_HASH_RE = re.compile(
        r"(?:(?<=^)|(?<=\s))#[a-zA-Z0-9_-]+(?=\s|$)"
    )

    def __init__(self):
        self.storage_path = get_env("FLATNOTES_PATH", mandatory=True)
        if not os.path.exists(self.storage_path):
            raise NotADirectoryError(
                f"'{self.storage_path}' is not a valid directory."
            )
        self.index = self._load_index()
        self._sync_index_with_retry(optimize=True)

    def create(self, data: NoteCreate) -> Note:
        """Create a new note."""
        title = normalize_note_title(data.title)
        filepath = self._path_from_title(title)
        content = data.content if data.content is not None else ""
        self._ensure_parent_dir(filepath)
        self._write_file(filepath, content)
        return Note(
            title=title,
            content=content,
            last_modified=os.path.getmtime(filepath),
        )

    def get(self, title: str) -> Note:
        """Get a specific note."""
        title = normalize_note_title(title)
        filepath = self._path_from_title(title)
        content = self._read_file(filepath)
        return Note(
            title=title,
            content=content,
            last_modified=os.path.getmtime(filepath),
        )

    def update(self, title: str, data: NoteUpdate) -> Note:
        """Update a specific note."""
        title = normalize_note_title(title)
        filepath = self._path_from_title(title)
        if data.new_title is not None:
            new_filepath = self._path_from_title(data.new_title)
            if filepath != new_filepath and os.path.isfile(new_filepath):
                # On case-insensitive filesystems, a change of case only
                # resolves to the note itself and must not count as a clash.
                try:
                    same_file = os.path.samefile(filepath, new_filepath)
                except OSError:
                    same_file = False
                if not same_file:
                    raise FileExistsError(
                        f"Failed to rename. '{data.new_title}' already exists."
                    )
            self._ensure_parent_dir(new_filepath)
            os.rename(filepath, new_filepath)
            title = normalize_note_title(data.new_title)
            filepath = new_filepath
        if data.new_content is not None:
            self._write_file(filepath, data.new_content, overwrite=True)
            content = data.new_content
        else:
            content = self._read_file(filepath)
        return Note(
            title=title,
            content=content,
            last_modified=os.path.getmtime(filepath),
        )

    def delete(self, title: str) -> None:
        """Delete a specific note."""
        title = normalize_note_title(title)
        filepath = self._path_from_title(title)
        os.remove(filepath)

    def search(
        self,
        term: str,
        sort: Literal["score", "title", "last_modified"] = "score",
        order: Literal["asc", "desc"] = "desc",
        limit: int = None,
    ) -> Tuple[SearchResult, ...]:
        """Search the index for the given term."""
        if limit is not None and limit < 1:
            return ()
        self._sync_index_with_retry()
        term = self._pre_process_search_term(term)
        with self.index.searcher() as searcher:
            # Parse Query
            if term == "*":
                query = Every()
            else:
                parser = MultifieldParser(
                    self._fieldnames_for_term(term), self.index.schema
                )
                parser.add_plugin(DateParserPlugin())
                query = parser.parse(term)

            # Determine Sort By
            # Note: For the 'sort' option, "score" is converted to None as
            # that is the default for searches anyway and it's quicker for
            # Whoosh if you specify None.
            sort = sort if sort in ["title", "last_modified"] else None

            # Determine Sort Direction
            # Note: Confusingly, when sorting by 'score', reverse = True means
            # asc so we have to flip the logic for that case!
            reverse = order == "desc"
            if sort is None:
                reverse = not reverse

            # Run Search
            results = searcher.search(
                query,
                sortedby=sort,
                reverse=reverse,
                limit=limit,
                terms=True,
            )
            return tuple(self._search_result_from_hit(hit) for hit in results)

    def get_tags(self) -> list[str]:
        """Return a list of all indexed tags. Note: Tags no longer in use will
        only be cleared when the index is next optimized."""
        self._sync_index_with_retry()
        with self.index.reader() as reader:
            tags = reader.field_terms("tags")
            return [tag for tag in tags]

    def get_sidebar(self) -> SidebarTree:
        """Return the folder tree and the notes in each folder, in the order
        saved in the sidebar manifest."""
        order = self._read_order()
        nodes = {"": {"path": "", "name": "", "folders": [], "notes": []}}
        for dirpath, dirnames, filenames in os.walk(self.storage_path):
            rel_dir = os.path.relpath(dirpath, self.storage_path)
            rel_dir = "" if rel_dir == "." else rel_dir.replace(os.sep, "/")
            # Hidden directories are internal (e.g. the search index), and
            # attachments is not a notes folder.
            dirnames[:] = sorted(
                dirname
                for dirname in dirnames
                if not dirname.startswith(".")
                and not (rel_dir == "" and dirname in RESERVED_DIR_NAMES)
            )
            for dirname in dirnames:
                path = dirname if not rel_dir else f"{rel_dir}/{dirname}"
                node = {
                    "path": path,
                    "name": dirname,
                    "folders": [],
                    "notes": [],
                }
                nodes[path] = node
                nodes[rel_dir]["folders"].append(node)
            for filename in filenames:
                if not filename.endswith(MARKDOWN_EXT):
                    continue
                title = filename[: -len(MARKDOWN_EXT)]
                if rel_dir:
                    title = f"{rel_dir}/{title}"
                try:
                    title = normalize_note_title(title)
                except ValueError:
                    continue
                try:
                    last_modified = os.path.getmtime(
                        os.path.join(dirpath, filename)
                    )
                except OSError:
                    continue
                nodes[rel_dir]["notes"].append(
                    {
                        "title": title,
                        "name": os.path.basename(title),
                        "last_modified": last_modified,
                    }
                )

        for path, node in nodes.items():
            entry = order.get(path, {})
            node["folders"].sort(
                key=lambda folder: self._ordered_key(
                    entry.get("folders", []),
                    folder["path"],
                    folder["name"],
                )
            )
            node["notes"].sort(
                key=lambda note: self._ordered_key(
                    entry.get("notes", []), note["title"], note["name"]
                )
            )

        def to_folder(node) -> SidebarFolder:
            return SidebarFolder(
                path=node["path"],
                name=node["name"],
                folders=[to_folder(child) for child in node["folders"]],
                notes=[SidebarNote(**note) for note in node["notes"]],
            )

        return SidebarTree(
            folders=[to_folder(node) for node in nodes[""]["folders"]],
            notes=[SidebarNote(**note) for note in nodes[""]["notes"]],
        )

    def _folder_path(self, path: str) -> str:
        parts = path.split("/")
        if parts[0] in RESERVED_DIR_NAMES:
            raise ValueError(f"'{parts[0]}' is a reserved folder name")
        return os.path.join(self.storage_path, *parts)

    def create_folder(self, path: str) -> None:
        """Create a folder and any missing parent folders."""
        path = normalize_folder_path(path)
        folder_path = self._folder_path(path)
        if os.path.exists(folder_path) and not os.path.isdir(folder_path):
            raise FileExistsError(f"'{path}' already exists.")
        os.makedirs(folder_path, exist_ok=True)

    def rename_folder(self, path: str, new_path: str) -> None:
        """Rename or move a folder and everything inside it."""
        path = normalize_folder_path(path)
        new_path = normalize_folder_path(new_path)
        if path == new_path:
            return
        folder_path = self._folder_path(path)
        new_folder_path = self._folder_path(new_path)
        if not os.path.isdir(folder_path):
            raise FileNotFoundError(f"'{path}' cannot be found.")
        if os.path.exists(new_folder_path):
            try:
                same_folder = os.path.samefile(folder_path, new_folder_path)
            except OSError:
                same_folder = False
            if not same_folder:
                raise FileExistsError(f"'{new_path}' already exists.")
        os.makedirs(os.path.dirname(new_folder_path), exist_ok=True)
        os.rename(folder_path, new_folder_path)
        self._remap_order_folder(path, new_path)

    def delete_folder(self, path: str, recursive: bool = False) -> None:
        """Delete a folder. A non-empty folder requires recursive=True."""
        path = normalize_folder_path(path)
        folder_path = self._folder_path(path)
        if not os.path.isdir(folder_path):
            raise FileNotFoundError(f"'{path}' cannot be found.")
        if not recursive:
            if os.listdir(folder_path):
                raise FolderNotEmptyError(f"'{path}' is not empty.")
            os.rmdir(folder_path)
        else:
            shutil.rmtree(folder_path)
        self._remove_order_folder(path)

    def set_sidebar_order(self, order: SidebarOrder) -> None:
        """Persist the display order of folders and notes for the directories
        included in the request. Unknown or invalid entries are ignored."""
        current = self._read_order()
        for directory, entry in order.order.items():
            if directory == "":
                directory_path = self.storage_path
            else:
                try:
                    directory = normalize_folder_path(directory)
                except ValueError:
                    continue
                try:
                    directory_path = self._folder_path(directory)
                except ValueError:
                    continue
                if not os.path.isdir(directory_path):
                    continue

            folders = []
            for folder in entry.folders:
                try:
                    folder = normalize_folder_path(folder)
                except ValueError:
                    continue
                if os.path.dirname(folder) != directory:
                    continue
                try:
                    folder_path = self._folder_path(folder)
                except ValueError:
                    continue
                if not os.path.isdir(folder_path):
                    continue
                if folder not in folders:
                    folders.append(folder)

            notes = []
            for note in entry.notes:
                try:
                    note = normalize_note_title(note)
                except ValueError:
                    continue
                if os.path.dirname(note) != directory:
                    continue
                if not os.path.isfile(self._path_from_title(note)):
                    continue
                if note not in notes:
                    notes.append(note)

            current[directory] = {"folders": folders, "notes": notes}
        self._write_order(current)

    @staticmethod
    def _ordered_key(entries, value, fallback):
        """Sort known entries in manifest order, then unknown entries
        alphabetically."""
        try:
            return (0, entries.index(value), "")
        except ValueError:
            return (1, 0, fallback.lower())

    def _read_order(self) -> dict:
        try:
            with open(self._order_path, "r", encoding="utf-8") as f:
                data = json.load(f)
        except (OSError, ValueError):
            return {}
        order = data.get("order") if isinstance(data, dict) else None
        if not isinstance(order, dict):
            return {}
        sanitized = {}
        for directory, entry in order.items():
            if not isinstance(directory, str) or not isinstance(entry, dict):
                continue
            folders = entry.get("folders", [])
            notes = entry.get("notes", [])
            sanitized[directory] = {
                "folders": [item for item in folders if isinstance(item, str)],
                "notes": [item for item in notes if isinstance(item, str)],
            }
        return sanitized

    def _write_order(self, order: dict) -> None:
        os.makedirs(self._index_path, exist_ok=True)
        temp_path = self._order_path + ".tmp"
        with open(temp_path, "w", encoding="utf-8") as f:
            json.dump({"version": 1, "order": order}, f)
        os.replace(temp_path, self._order_path)

    @staticmethod
    def _replace_folder_prefix(value, old, new):
        if value == old:
            return new
        if value.startswith(old + "/"):
            return new + value[len(old) :]
        return value

    @staticmethod
    def _replace_note_prefix(value, old, new):
        if value.startswith(old + "/"):
            return new + value[len(old) :]
        return value

    def _remap_order_folder(self, old, new) -> None:
        order = self._read_order()
        remapped = {}
        for directory, entry in order.items():
            remapped[self._replace_folder_prefix(directory, old, new)] = {
                "folders": [
                    self._replace_folder_prefix(folder, old, new)
                    for folder in entry["folders"]
                ],
                "notes": [
                    self._replace_note_prefix(note, old, new)
                    for note in entry["notes"]
                ],
            }
        self._write_order(remapped)

    def _remove_order_folder(self, path) -> None:
        order = self._read_order()
        cleaned = {}
        for directory, entry in order.items():
            if directory == path or directory.startswith(path + "/"):
                continue
            cleaned[directory] = {
                "folders": [
                    folder
                    for folder in entry["folders"]
                    if not (folder == path or folder.startswith(path + "/"))
                ],
                "notes": [
                    note
                    for note in entry["notes"]
                    if not note.startswith(path + "/")
                ],
            }
        self._write_order(cleaned)

    @property
    def _index_path(self):
        return os.path.join(self.storage_path, ".flatnotes")

    @property
    def _order_path(self):
        return os.path.join(self._index_path, SIDEBAR_ORDER_FILE)

    def _path_from_title(self, title: str) -> str:
        parts = title.split("/")
        if len(parts) > 1 and parts[0] in RESERVED_DIR_NAMES:
            raise ValueError(f"'{parts[0]}' is a reserved folder name")
        if any(part.startswith(".") for part in parts[:-1]):
            raise ValueError("notes cannot be stored in hidden folders")
        return os.path.join(self.storage_path, *parts) + MARKDOWN_EXT

    @staticmethod
    def _ensure_parent_dir(filepath: str) -> None:
        parent = os.path.dirname(filepath)
        if parent:
            os.makedirs(parent, exist_ok=True)

    def _get_by_filename(self, filename: str) -> Note | None:
        """Get a note by its filename. Return None for files that cannot be
        read or served, so a single bad file cannot break indexing."""
        try:
            title = normalize_note_title(self._strip_ext(filename))
            filepath = self._path_from_title(title)
            content = self._read_file(filepath)
            return Note(
                title=title,
                content=content,
                last_modified=os.path.getmtime(filepath),
            )
        except (OSError, UnicodeDecodeError, ValueError) as error:
            logger.warning(f"Skipping '{filename}': {error}")
            return None

    def _load_index(self) -> Index:
        """Load the note index or create new if not exists."""
        index_dir_exists = os.path.exists(self._index_path)
        if index_dir_exists and whoosh.index.exists_in(
            self._index_path, indexname=INDEX_SCHEMA_VERSION
        ):
            logger.info("Loading existing index")
            return whoosh.index.open_dir(
                self._index_path, indexname=INDEX_SCHEMA_VERSION
            )
        else:
            if index_dir_exists:
                logger.info("Deleting outdated index")
                # Keep app data that happens to live beside the index.
                self._clear_dir(
                    self._index_path,
                    keep={SIDEBAR_ORDER_FILE, "last_totp"},
                )
            else:
                os.mkdir(self._index_path)
            logger.info("Creating new index")
            return whoosh.index.create_in(
                self._index_path, IndexSchema, indexname=INDEX_SCHEMA_VERSION
            )

    @classmethod
    def _extract_tags(cls, content) -> Tuple[str, Set[str]]:
        """Strip tags from the given content and return a tuple consisting of:

        - The content without the tags.
        - A set of tags converted to lowercase.

        Tags inside code blocks are left alone: they are not tags, and the
        code must stay searchable."""
        code_block_spans = [
            match.span() for match in cls.CODEBLOCK_RE.finditer(content)
        ]

        def in_code_block(match) -> bool:
            return any(
                start <= match.start() < end for start, end in code_block_spans
            )

        tags = {
            match.group(0)[1:].lower()
            for match in cls.TAGS_WITH_HASH_RE.finditer(content)
            if not in_code_block(match)
        }
        content_ex_tags = cls.TAGS_WITH_HASH_RE.sub(
            lambda match: match.group(0) if in_code_block(match) else "",
            content,
        )
        return (content_ex_tags, tags)

    def _add_note_to_index(
        self, writer: writing.IndexWriter, note: Note
    ) -> None:
        """Add a Note object to the index using the given writer. If the
        filename already exists in the index an update will be performed
        instead."""
        content_ex_tags, tag_set = self._extract_tags(note.content)
        tag_string = " ".join(tag_set)
        writer.update_document(
            filename=note.title + MARKDOWN_EXT,
            last_modified=datetime.fromtimestamp(note.last_modified),
            title=note.title,
            content=content_ex_tags,
            tags=tag_string,
        )

    def _list_all_note_filenames(self) -> List[str]:
        """Return a list of all note filenames relative to the notes
        directory, including dotfiles but excluding hidden directories."""
        filenames = []
        for dirpath, dirnames, files in os.walk(self.storage_path):
            rel_dir = os.path.relpath(dirpath, self.storage_path)
            rel_dir = "" if rel_dir == "." else rel_dir.replace(os.sep, "/")
            dirnames[:] = sorted(
                dirname
                for dirname in dirnames
                if not dirname.startswith(".")
                and not (rel_dir == "" and dirname in RESERVED_DIR_NAMES)
            )
            for filename in files:
                if not filename.endswith(MARKDOWN_EXT):
                    continue
                if not os.path.isfile(os.path.join(dirpath, filename)):
                    continue
                if rel_dir:
                    filename = f"{rel_dir}/{filename}"
                filenames.append(filename)
        return sorted(filenames)

    def _sync_index(self, optimize: bool = False, clean: bool = False) -> None:
        """Synchronize the index with the notes directory.
        Specify clean=True to completely rebuild the index"""
        indexed = set()
        writer = self.index.writer()
        try:
            if clean:
                writer.mergetype = writing.CLEAR  # Clear the index
            with self.index.searcher() as searcher:
                for idx_note in searcher.all_stored_fields():
                    idx_filename = idx_note["filename"]
                    try:
                        self._path_from_title(self._strip_ext(idx_filename))
                    except ValueError:
                        writer.delete_by_term("filename", idx_filename)
                        continue
                    idx_filepath = os.path.join(
                        self.storage_path, idx_filename
                    )
                    # Delete missing
                    if not os.path.exists(idx_filepath):
                        writer.delete_by_term("filename", idx_filename)
                        logger.info(f"'{idx_filename}' removed from index")
                    # Update modified
                    elif (
                        datetime.fromtimestamp(os.path.getmtime(idx_filepath))
                        != idx_note["last_modified"]
                    ):
                        logger.info(f"'{idx_filename}' updated")
                        note = self._get_by_filename(idx_filename)
                        if note is not None:
                            self._add_note_to_index(writer, note)
                            indexed.add(idx_filename)
                        else:
                            writer.delete_by_term("filename", idx_filename)
                    # Ignore already indexed
                    else:
                        indexed.add(idx_filename)
            # Add new
            for filename in self._list_all_note_filenames():
                if filename not in indexed:
                    note = self._get_by_filename(filename)
                    if note is not None:
                        self._add_note_to_index(writer, note)
                        logger.info(f"'{filename}' added to index")
                    else:
                        # Drop any stale entry for a file we cannot serve.
                        writer.delete_by_term("filename", filename)
            writer.commit(optimize=optimize)
        except BaseException:
            # Never leave a writer open: it would hold the index lock and
            # stop every later sync from running.
            writer.cancel()
            raise
        logger.info("Index synchronized")

    def _sync_index_with_retry(
        self,
        optimize: bool = False,
        clean: bool = False,
        max_retries: int = 8,
        retry_delay: float = 0.25,
    ) -> None:
        for _ in range(max_retries):
            try:
                self._sync_index(optimize=optimize, clean=clean)
                return
            except LockError:
                logger.warning(f"Index locked, retrying in {retry_delay}s")
                time.sleep(retry_delay)
        logger.error(f"Failed to sync index after {max_retries} retries")

    @classmethod
    def _pre_process_search_term(cls, term):
        term = term.strip()
        # Replace "#tagname" with "tags:tagname"
        term = re.sub(
            cls.TAGS_WITH_HASH_RE,
            lambda tag: "tags:" + tag.group(0)[1:],
            term,
        )
        return term

    @staticmethod
    def _strip_ext(filename):
        """Return the given filename without the extension."""
        return os.path.splitext(filename)[0]

    @staticmethod
    def _clear_dir(path, keep=None):
        """Delete all contents of the given directory, except names in
        keep."""
        keep = keep or set()
        for item in os.listdir(path):
            if item in keep:
                continue
            item_path = os.path.join(path, item)
            if os.path.isfile(item_path):
                os.remove(item_path)
            elif os.path.isdir(item_path):
                shutil.rmtree(item_path)

    def _search_result_from_hit(self, hit: Hit):
        matched_fields = self._get_matched_fields(hit.matched_terms())

        title = self._strip_ext(hit["filename"])
        last_modified = hit["last_modified"].timestamp()

        # If the search was ordered using a text field then hit.score is the
        # value of that field. This isn't useful so only set self._score if it
        # is a float.
        score = hit.score if type(hit.score) is float else None

        if "title" in matched_fields:
            hit.results.fragmenter = WholeFragmenter()
            title_highlights = hit.highlights("title", text=title)
        else:
            title_highlights = None

        if "content" in matched_fields:
            hit.results.fragmenter = ContextFragmenter()
            content = self._read_file(self._path_from_title(title))
            content_ex_tags, _ = FileSystemNotes._extract_tags(content)
            content_highlights = hit.highlights(
                "content",
                text=content_ex_tags,
            )
        else:
            content_highlights = None

        tag_matches = (
            [field[1] for field in hit.matched_terms() if field[0] == "tags"]
            if "tags" in matched_fields
            else None
        )

        return SearchResult(
            title=title,
            last_modified=last_modified,
            score=score,
            title_highlights=title_highlights,
            content_highlights=content_highlights,
            tag_matches=tag_matches,
        )

    def _fieldnames_for_term(self, term: str) -> List[str]:
        """Return a list of field names to search based on the given term. If
        the term includes a phrase then only search title and content. If the
        term does not include a phrase then also search tags."""
        fields = ["title", "content"]
        if '"' not in term:
            # If the term does not include a phrase then also search tags
            fields.append("tags")
        return fields

    @staticmethod
    def _get_matched_fields(matched_terms):
        """Return a set of matched fields from a set of ('field', 'term') "
        "tuples generated by whoosh.searching.Hit.matched_terms()."""
        return set([matched_term[0] for matched_term in matched_terms])

    @staticmethod
    def _read_file(filepath: str):
        logger.debug(f"Reading from '{filepath}'")
        with open(filepath, "r") as f:
            content = f.read()
        return content

    @staticmethod
    def _write_file(filepath: str, content: str, overwrite: bool = False):
        logger.debug(f"Writing to '{filepath}'")
        with open(filepath, "w" if overwrite else "x") as f:
            f.write(content)
