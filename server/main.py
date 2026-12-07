from typing import List, Literal, Optional

from fastapi import (
    APIRouter,
    Depends,
    FastAPI,
    HTTPException,
    Query,
    UploadFile,
)
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles

import api_messages
from attachments.base import BaseAttachments
from attachments.models import AttachmentCreateResponse
from auth.base import BaseAuth
from auth.models import Login, Token
from global_config import AuthType, GlobalConfig, GlobalConfigResponseModel
from helpers import replace_base_href
from notes.base import BaseNotes, FolderNotEmptyError
from notes.models import (
    Folder,
    FolderCreate,
    FolderUpdate,
    Note,
    NoteCreate,
    NoteUpdate,
    SearchResult,
    SidebarOrder,
    SidebarTree,
)

global_config = GlobalConfig()
auth: BaseAuth = global_config.load_auth()
note_storage: BaseNotes = global_config.load_note_storage()
attachment_storage: BaseAttachments = global_config.load_attachment_storage()
auth_deps = [Depends(auth.authenticate)] if auth else []
router = APIRouter()
app = FastAPI(
    docs_url=global_config.path_prefix + "/docs",
    openapi_url=global_config.path_prefix + "/openapi.json",
)
replace_base_href("client/dist/index.html", global_config.path_prefix)


# region UI
@router.get("/", include_in_schema=False)
@router.get("/login", include_in_schema=False)
@router.get("/search", include_in_schema=False)
@router.get("/new", include_in_schema=False)
@router.get("/note/{title:path}", include_in_schema=False)
def root(title: str = ""):
    with open("client/dist/index.html", "r", encoding="utf-8") as f:
        html = f.read()
    return HTMLResponse(content=html)


# endregion


# region Auth
if global_config.auth_type not in [AuthType.NONE, AuthType.READ_ONLY]:

    @router.post("/api/token", response_model=Token)
    def token(data: Login):
        try:
            return auth.login(data)
        except ValueError:
            raise HTTPException(
                status_code=401, detail=api_messages.login_failed
            )


@router.get("/api/auth-check", dependencies=auth_deps)
def auth_check() -> str:
    """A lightweight endpoint that simply returns 'OK' if the user is
    authenticated."""
    return "OK"


# endregion


# region Notes
# Get Note
@router.get(
    "/api/notes/{title:path}",
    dependencies=auth_deps,
    response_model=Note,
)
def get_note(title: str):
    """Get a specific note."""
    try:
        return note_storage.get(title)
    except ValueError:
        raise HTTPException(
            status_code=400, detail=api_messages.invalid_note_title
        )
    except FileNotFoundError:
        raise HTTPException(404, api_messages.note_not_found)


if global_config.auth_type != AuthType.READ_ONLY:
    # Create Note
    @router.post(
        "/api/notes",
        dependencies=auth_deps,
        response_model=Note,
    )
    def post_note(note: NoteCreate):
        """Create a new note."""
        try:
            return note_storage.create(note)
        except ValueError:
            raise HTTPException(
                status_code=400,
                detail=api_messages.invalid_note_title,
            )
        except FileExistsError:
            raise HTTPException(
                status_code=409, detail=api_messages.note_exists
            )

    # Update Note
    @router.patch(
        "/api/notes/{title:path}",
        dependencies=auth_deps,
        response_model=Note,
    )
    def patch_note(title: str, data: NoteUpdate):
        try:
            return note_storage.update(title, data)
        except ValueError:
            raise HTTPException(
                status_code=400,
                detail=api_messages.invalid_note_title,
            )
        except FileExistsError:
            raise HTTPException(
                status_code=409, detail=api_messages.note_exists
            )
        except FileNotFoundError:
            raise HTTPException(404, api_messages.note_not_found)

    # Delete Note
    @router.delete(
        "/api/notes/{title:path}",
        dependencies=auth_deps,
        response_model=None,
    )
    def delete_note(title: str):
        try:
            note_storage.delete(title)
        except ValueError:
            raise HTTPException(
                status_code=400,
                detail=api_messages.invalid_note_title,
            )
        except FileNotFoundError:
            raise HTTPException(404, api_messages.note_not_found)


# endregion


# region Sidebar
@router.get(
    "/api/sidebar",
    dependencies=auth_deps,
    response_model=SidebarTree,
)
def get_sidebar():
    """Get the folder tree and the notes inside each folder."""
    return note_storage.get_sidebar()


if global_config.auth_type != AuthType.READ_ONLY:

    @router.put(
        "/api/sidebar/order",
        dependencies=auth_deps,
        response_model=None,
    )
    def set_sidebar_order(order: SidebarOrder):
        """Save the display order of folders and notes."""
        try:
            note_storage.set_sidebar_order(order)
        except ValueError:
            raise HTTPException(
                status_code=400, detail=api_messages.invalid_folder_path
            )


# endregion


# region Folders
if global_config.auth_type != AuthType.READ_ONLY:

    @router.post(
        "/api/folders",
        dependencies=auth_deps,
        response_model=Folder,
        status_code=201,
    )
    def create_folder(data: FolderCreate):
        """Create a folder, including missing parent folders."""
        try:
            note_storage.create_folder(data.path)
        except ValueError:
            raise HTTPException(
                status_code=400, detail=api_messages.invalid_folder_path
            )
        except FileExistsError:
            raise HTTPException(
                status_code=409, detail=api_messages.folder_exists
            )
        return Folder(path=data.path)

    @router.patch(
        "/api/folders/{path:path}",
        dependencies=auth_deps,
        response_model=Folder,
    )
    def rename_folder(path: str, data: FolderUpdate):
        """Rename or move a folder and everything inside it."""
        try:
            note_storage.rename_folder(path, data.new_path)
        except ValueError:
            raise HTTPException(
                status_code=400, detail=api_messages.invalid_folder_path
            )
        except FileExistsError:
            raise HTTPException(
                status_code=409, detail=api_messages.folder_exists
            )
        except FileNotFoundError:
            raise HTTPException(
                status_code=404, detail=api_messages.folder_not_found
            )
        return Folder(path=data.new_path)

    @router.delete(
        "/api/folders/{path:path}",
        dependencies=auth_deps,
        response_model=None,
    )
    def delete_folder(path: str, recursive: bool = False):
        """Delete a folder. Non-empty folders need recursive=true."""
        try:
            note_storage.delete_folder(path, recursive=recursive)
        except ValueError:
            raise HTTPException(
                status_code=400, detail=api_messages.invalid_folder_path
            )
        except FolderNotEmptyError:
            raise HTTPException(
                status_code=409, detail=api_messages.folder_not_empty
            )
        except FileNotFoundError:
            raise HTTPException(
                status_code=404, detail=api_messages.folder_not_found
            )


# endregion


# region Search
@router.get(
    "/api/search",
    dependencies=auth_deps,
    response_model=List[SearchResult],
)
def search(
    term: str,
    sort: Literal["score", "title", "lastModified"] = "score",
    order: Literal["asc", "desc"] = "desc",
    limit: Optional[int] = Query(default=None, ge=0),
):
    """Perform a full text search on all notes."""
    if sort == "lastModified":
        sort = "last_modified"
    return note_storage.search(term, sort=sort, order=order, limit=limit)


@router.get(
    "/api/tags",
    dependencies=auth_deps,
    response_model=List[str],
)
def get_tags():
    """Get a list of all indexed tags."""
    return note_storage.get_tags()


# endregion


# region Config
@router.get("/api/config", response_model=GlobalConfigResponseModel)
def get_config():
    """Retrieve server-side config required for the UI."""
    return GlobalConfigResponseModel(
        auth_type=global_config.auth_type,
        quick_access_hide=global_config.quick_access_hide,
        quick_access_title=global_config.quick_access_title,
        quick_access_term=global_config.quick_access_term,
        quick_access_sort=global_config.quick_access_sort,
        quick_access_limit=global_config.quick_access_limit,
    )


# endregion


# region Attachments
# Get Attachment
@router.get(
    "/api/attachments/{filename}",
    dependencies=auth_deps,
)
# Include a secondary route used to create relative URLs that can be used
# outside the context of flatnotes (e.g. "/attachments/image.jpg").
@router.get(
    "/attachments/{filename}",
    dependencies=auth_deps,
    include_in_schema=False,
)
def get_attachment(filename: str):
    """Download an attachment."""
    try:
        return attachment_storage.get(filename)
    except ValueError:
        raise HTTPException(
            status_code=400,
            detail=api_messages.invalid_attachment_filename,
        )
    except FileNotFoundError:
        raise HTTPException(
            status_code=404, detail=api_messages.attachment_not_found
        )


if global_config.auth_type != AuthType.READ_ONLY:
    # Create Attachment
    @router.post(
        "/api/attachments",
        dependencies=auth_deps,
        response_model=AttachmentCreateResponse,
    )
    def post_attachment(file: UploadFile):
        """Upload an attachment."""
        try:
            return attachment_storage.create(file)
        except ValueError:
            raise HTTPException(
                status_code=400,
                detail=api_messages.invalid_attachment_filename,
            )
        except FileExistsError:
            raise HTTPException(409, api_messages.attachment_exists)


# endregion


# region Healthcheck
@router.get("/health")
def healthcheck() -> str:
    """A lightweight endpoint that simply returns 'OK' to indicate the server
    is running."""
    return "OK"


# endregion

app.include_router(router, prefix=global_config.path_prefix)
app.mount(
    global_config.path_prefix,
    StaticFiles(directory="client/dist"),
    name="dist",
)
