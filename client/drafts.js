// Drafts are stored in the browser, keyed by note title. The "draft:" prefix
// keeps them apart from other application keys such as "token" and
// "darkTheme", which are also stored in localStorage/sessionStorage.
const draftPrefix = "draft:";

function draftKey(title) {
  return `${draftPrefix}${title ?? ""}`;
}

export function storeDraft(title, content, persist) {
  const storage = persist ? localStorage : sessionStorage;
  storage.setItem(draftKey(title), content);
}

export function getStoredDraft(title) {
  return (
    localStorage.getItem(draftKey(title)) ??
    sessionStorage.getItem(draftKey(title))
  );
}

export function clearStoredDraft(title) {
  localStorage.removeItem(draftKey(title));
  sessionStorage.removeItem(draftKey(title));
}

// Move drafts along with a renamed note or folder so unsaved content is not
// orphaned under the old title.
export function moveStoredDrafts(oldPath, newPath) {
  [localStorage, sessionStorage].forEach((storage) => {
    Object.keys(storage)
      .filter((key) => key.startsWith(draftPrefix))
      .forEach((key) => {
        const title = key.slice(draftPrefix.length);
        if (title === oldPath || title.startsWith(oldPath + "/")) {
          const newTitle = newPath + title.slice(oldPath.length);
          storage.setItem(draftPrefix + newTitle, storage.getItem(key));
          storage.removeItem(key);
        }
      });
  });
}

export function clearAllDrafts() {
  [localStorage, sessionStorage].forEach((storage) => {
    Object.keys(storage)
      .filter((key) => key.startsWith(draftPrefix))
      .forEach((key) => storage.removeItem(key));
  });
}
