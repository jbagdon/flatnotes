<template>
  <aside
    class="fixed inset-y-0 left-0 z-40 flex w-64 -translate-x-full flex-col overflow-hidden border-r border-theme-border bg-theme-background transition-transform duration-200 md:static md:z-0 md:translate-x-0 md:transition-[width] print:hidden"
    :class="open ? 'translate-x-0 md:w-64' : 'md:w-0 md:border-r-0'"
    :inert="!open"
    :aria-hidden="!open"
    aria-label="Notes sidebar"
  >
    <div class="flex h-full w-64 shrink-0 flex-col">
      <!-- Header -->
      <div class="flex items-center justify-between px-3 pb-2 pt-4">
        <span
          class="text-xs font-bold uppercase tracking-wide text-theme-text-very-muted"
          >Folders</span
        >
        <div class="flex items-center">
          <CustomButton
            v-if="canModify"
            :iconPath="mdilFolderPlus"
            title="New folder"
            @click="openCreateFolder('')"
          />
          <CustomButton
            class="ml-1 md:hidden"
            :iconPath="mdiClose"
            title="Close sidebar"
            @click="$emit('close')"
          />
        </div>
      </div>

      <!-- Tree -->
      <div
        class="flex-1 overflow-y-auto px-2 pb-4"
        @dragover.prevent="clearDropHint"
      >
        <ul v-if="rows.length">
          <li v-for="row in rows" :key="row.key">
            <div
              v-if="showDropLine(row, 'before')"
              class="mx-1 h-0.5 rounded bg-theme-brand"
            ></div>

            <!-- Folder -->
            <div
              v-if="row.type === 'folder'"
              class="group flex cursor-pointer items-center gap-1 rounded py-1 pr-1 text-sm hover:bg-theme-background-elevated"
              :class="rowHighlight(row)"
              :style="{ paddingLeft: `${6 + row.depth * 14}px` }"
              :draggable="canModify"
              :title="row.folder.path"
              @click="toggleFolder(row.folder.path)"
              @dragstart="onDragStart($event, row)"
              @dragend="onDragEnd"
              @dragover.prevent.stop="onDragOver($event, row)"
              @drop.prevent.stop="onDrop($event, row)"
            >
              <IconLabel
                :iconPath="
                  isExpanded(row.folder.path)
                    ? mdilChevronDown
                    : mdilChevronRight
                "
                iconSize="16"
                class="shrink-0 text-theme-text-muted"
              />
              <IconLabel
                :iconPath="
                  isExpanded(row.folder.path) ? mdilFolderMultiple : mdilFolder
                "
                iconSize="18"
                class="shrink-0 text-theme-text-muted"
              />
              <span class="min-w-0 flex-1 truncate">{{ row.folder.name }}</span>
              <span
                v-if="noteCount(row.folder)"
                class="text-xs text-theme-text-very-muted"
                >{{ noteCount(row.folder) }}</span
              >
              <button
                v-if="canModify"
                type="button"
                class="rounded p-1 text-theme-text-muted opacity-100 hover:bg-theme-background hover:text-theme-text md:opacity-0 md:group-hover:opacity-100"
                title="Folder actions"
                @click.stop="toggleFolderMenu($event, row.folder)"
              >
                <IconLabel :iconPath="mdilDotsVertical" iconSize="16" />
              </button>
            </div>

            <!-- Note -->
            <RouterLink
              v-else
              :to="{ name: 'note', params: { title: row.note.title } }"
              class="group flex items-center gap-1 rounded py-1 pr-2 text-sm text-theme-text-muted hover:bg-theme-background-elevated hover:text-theme-text"
              :class="[
                rowHighlight(row),
                isActiveNote(row.note)
                  ? 'bg-theme-background-elevated text-theme-text'
                  : '',
              ]"
              :style="{ paddingLeft: `${22 + row.depth * 14}px` }"
              :draggable="canModify"
              :title="row.note.title"
              @dragstart="onDragStart($event, row)"
              @dragend="onDragEnd"
              @dragover.prevent.stop="onDragOver($event, row)"
              @drop.prevent.stop="onDrop($event, row)"
            >
              <IconLabel
                :iconPath="mdilNoteText"
                iconSize="18"
                class="shrink-0 text-theme-text-very-muted"
              />
              <span class="min-w-0 flex-1 truncate">{{ row.note.name }}</span>
            </RouterLink>

            <div
              v-if="showDropLine(row, 'after')"
              class="mx-1 h-0.5 rounded bg-theme-brand"
            ></div>
          </li>
        </ul>

        <p v-else class="px-2 py-6 text-center text-sm text-theme-text-muted">
          No notes yet.
        </p>

        <!-- Move to top level -->
        <div
          v-if="dragItem"
          class="mt-2 rounded border border-dashed border-theme-border px-2 py-3 text-center text-xs text-theme-text-muted"
          @dragover.prevent
          @drop.prevent.stop="onRootDrop"
        >
          Drop here to move to the top level
        </div>
      </div>
    </div>
  </aside>

  <!-- Mobile backdrop -->
  <div
    v-if="open"
    class="fixed inset-0 z-30 bg-slate-950/30 md:hidden"
    @click="$emit('close')"
  ></div>

  <!-- Folder actions -->
  <PrimeMenu ref="folderMenu" :model="folderMenuItems" :popup="true" />

  <!-- Create / Rename Folder -->
  <Modal v-model="isFolderModalVisible">
    <div class="px-6 py-4">
      <div class="mb-4 text-xl">
        {{ folderModal.mode === "create" ? "New Folder" : "Rename Folder" }}
      </div>
      <label class="mb-1 block text-sm text-theme-text-muted"
        >Folder name</label
      >
      <TextInput
        v-model="folderModal.value"
        v-focus
        placeholder="Folder name"
        @keydown.enter.prevent="submitFolderModal"
      />
      <p class="mt-2 text-sm text-theme-text-muted">
        {{
          folderModal.parent
            ? `Inside ${folderModal.parent}`
            : "At the top level"
        }}
      </p>
      <p v-if="folderModal.error" class="mt-2 text-sm text-theme-danger">
        {{ folderModal.error }}
      </p>
      <div class="mt-6 flex justify-end">
        <CustomButton
          label="Cancel"
          class="mr-2"
          @click="isFolderModalVisible = false"
        />
        <CustomButton label="Save" style="cta" @click="submitFolderModal" />
      </div>
    </div>
  </Modal>

  <!-- Delete Folder -->
  <ConfirmModal
    v-model="isDeleteModalVisible"
    title="Delete Folder"
    :message="deleteMessage"
    confirmButtonText="Delete"
    confirmButtonStyle="danger"
    @confirm="confirmDeleteFolder"
  />
</template>

<script setup>
import { mdiClose } from "@mdi/js";
import {
  mdilChevronDown,
  mdilChevronRight,
  mdilDelete,
  mdilDotsVertical,
  mdilFilePlus,
  mdilFolder,
  mdilFolderMultiple,
  mdilFolderPlus,
  mdilNoteText,
  mdilPencil,
} from "@mdi/light-js";
import { useToast } from "primevue/usetoast";
import { computed, onMounted, reactive, ref, watch } from "vue";
import { RouterLink, useRoute, useRouter } from "vue-router";

import {
  apiErrorHandler,
  createFolder,
  deleteFolder,
  getSidebar,
  renameFolder,
  saveSidebarOrder,
  updateNote,
} from "../api.js";
import ConfirmModal from "../components/ConfirmModal.vue";
import CustomButton from "../components/CustomButton.vue";
import IconLabel from "../components/IconLabel.vue";
import Modal from "../components/Modal.vue";
import PrimeMenu from "../components/PrimeMenu.vue";
import TextInput from "../components/TextInput.vue";
import { authTypes } from "../constants.js";
import { moveStoredDrafts } from "../drafts.js";
import { useGlobalStore } from "../globalStore.js";
import { getToastOptions } from "../helpers.js";

defineProps({
  open: Boolean,
});
const emit = defineEmits(["close"]);

const EXPANDED_KEY = "sidebarExpandedFolders";
const globalStore = useGlobalStore();
const route = useRoute();
const router = useRouter();
const toast = useToast();

const tree = ref({ folders: [], notes: [] });
const expanded = ref(loadExpanded());
const dragItem = ref(null);
const dropHint = ref(null);

const folderMenu = ref();
const menuFolder = ref(null);

const isFolderModalVisible = ref(false);
const folderModal = reactive({
  mode: "create",
  parent: "",
  path: "",
  value: "",
  error: "",
});

const isDeleteModalVisible = ref(false);
const deleteTarget = ref(null);

const canModify = computed(
  () => globalStore.config.authType !== authTypes.readOnly,
);

const rows = computed(() => {
  const result = [];
  function walk(node, depth) {
    for (const folder of node.folders) {
      result.push({
        type: "folder",
        key: `folder:${folder.path}`,
        folder,
        depth,
        parent: node.path || "",
      });
      if (isExpanded(folder.path)) {
        walk(folder, depth + 1);
      }
    }
    for (const note of node.notes) {
      result.push({
        type: "note",
        key: `note:${note.title}`,
        note,
        depth,
        parent: node.path || "",
      });
    }
  }
  walk(tree.value, 0);
  return result;
});

const folderMenuItems = computed(() => {
  if (!menuFolder.value) {
    return [];
  }
  const folder = menuFolder.value;
  return [
    {
      label: "New Note",
      icon: mdilFilePlus,
      command: () => newNoteInFolder(folder.path),
    },
    {
      label: "New Subfolder",
      icon: mdilFolderPlus,
      command: () => openCreateFolder(folder.path),
    },
    {
      label: "Rename",
      icon: mdilPencil,
      command: () => openRenameFolder(folder),
    },
    { separator: true },
    {
      label: "Delete",
      icon: mdilDelete,
      command: () => openDeleteFolder(folder),
    },
  ];
});

const deleteNoteCount = computed(() =>
  deleteTarget.value ? noteCount(deleteTarget.value) : 0,
);

const deleteMessage = computed(() => {
  if (!deleteTarget.value) {
    return "";
  }
  const folder = deleteTarget.value;
  if (deleteNoteCount.value) {
    const noun = deleteNoteCount.value === 1 ? "note" : "notes";
    return `Delete '${folder.name}' and the ${deleteNoteCount.value} ${noun} inside? This cannot be undone.`;
  }
  return `Delete the empty folder '${folder.name}'?`;
});

// Loading
async function loadTree() {
  try {
    tree.value = await getSidebar();
    expandActiveNote();
  } catch (error) {
    apiErrorHandler(error, toast);
  }
}

function expandActiveNote() {
  const title =
    route.name === "note" && typeof route.params.title === "string"
      ? route.params.title
      : "";
  if (title) {
    expandAncestors(title);
  }
}

onMounted(loadTree);
watch(() => route.fullPath, loadTree);
watch(
  () => globalStore.config.authType,
  (authType) => {
    if (authType === authTypes.readOnly) {
      clearDrag();
    }
  },
);

// Expansion
function loadExpanded() {
  try {
    const stored = JSON.parse(localStorage.getItem(EXPANDED_KEY));
    return new Set(Array.isArray(stored) ? stored : []);
  } catch {
    return new Set();
  }
}

function saveExpanded() {
  localStorage.setItem(
    EXPANDED_KEY,
    JSON.stringify(Array.from(expanded.value)),
  );
}

function isExpanded(path) {
  return expanded.value.has(path);
}

function toggleFolder(path) {
  if (expanded.value.has(path)) {
    expanded.value.delete(path);
  } else {
    expanded.value.add(path);
  }
  saveExpanded();
}

function expandAncestors(title) {
  const parts = title.split("/");
  parts.pop();
  let path = "";
  let changed = false;
  for (const part of parts) {
    path = path ? `${path}/${part}` : part;
    if (!expanded.value.has(path)) {
      expanded.value.add(path);
      changed = true;
    }
  }
  if (changed) {
    saveExpanded();
  }
}

function remapExpanded(oldPath, newPath) {
  let changed = false;
  for (const path of Array.from(expanded.value)) {
    if (path === oldPath || path.startsWith(oldPath + "/")) {
      expanded.value.delete(path);
      expanded.value.add(newPath + path.slice(oldPath.length));
      changed = true;
    }
  }
  if (changed) {
    saveExpanded();
  }
}

// Tree helpers
function dirname(path) {
  const index = path.lastIndexOf("/");
  return index === -1 ? "" : path.slice(0, index);
}

function basename(path) {
  return path.slice(path.lastIndexOf("/") + 1);
}

function joinPath(parent, name) {
  return parent ? `${parent}/${name}` : name;
}

function folderNode(path) {
  if (!path) {
    return tree.value;
  }
  return findFolder(tree.value, path);
}

function findFolder(node, path) {
  if ((node.path || "") === path) {
    return node;
  }
  for (const folder of node.folders) {
    const found = findFolder(folder, path);
    if (found) {
      return found;
    }
  }
  return null;
}

function noteCount(folder) {
  return (
    folder.notes.length +
    folder.folders.reduce((total, child) => total + noteCount(child), 0)
  );
}

function isActiveNote(note) {
  return route.name === "note" && route.params.title === note.title;
}

function isDirtyNote(title) {
  return Boolean(title) && globalStore.dirtyNoteTitle === title;
}

function folderContainsDirtyNote(path) {
  const dirtyTitle = globalStore.dirtyNoteTitle;
  return (
    Boolean(dirtyTitle) &&
    (dirtyTitle === path || dirtyTitle.startsWith(path + "/"))
  );
}

function dirtyNoteToast() {
  toast.add(
    getToastOptions(
      "Save or discard your changes before moving this note.",
      "Unsaved Changes",
      "error",
    ),
  );
}

function dirtyFolderToast() {
  toast.add(
    getToastOptions(
      "Save or discard your changes before changing this folder.",
      "Unsaved Changes",
      "error",
    ),
  );
}

// Folder menu
function toggleFolderMenu(event, folder) {
  menuFolder.value = folder;
  folderMenu.value.toggle(event);
}

function newNoteInFolder(folderPath) {
  router.push({ name: "new", query: { folder: folderPath } });
  closeOnMobile();
}

function closeOnMobile() {
  if (window.innerWidth < 768) {
    emit("close");
  }
}

// Folder create / rename
function openCreateFolder(parent) {
  folderModal.mode = "create";
  folderModal.parent = parent;
  folderModal.path = "";
  folderModal.value = "";
  folderModal.error = "";
  isFolderModalVisible.value = true;
}

function openRenameFolder(folder) {
  if (folderContainsDirtyNote(folder.path)) {
    dirtyFolderToast();
    return;
  }
  folderModal.mode = "rename";
  folderModal.parent = dirname(folder.path);
  folderModal.path = folder.path;
  folderModal.value = folder.name;
  folderModal.error = "";
  isFolderModalVisible.value = true;
}

function validateFolderName(value) {
  if (!value.trim()) {
    return "Enter a folder name.";
  }
  if (/[<>:"\\|?*]/.test(value)) {
    return 'Folder names cannot include any of: <>:"\\|?*';
  }
  for (const part of value.trim().split("/")) {
    if (!part.trim() || part === "." || part === "..") {
      return "Folder names cannot be empty, '.' or '..'.";
    }
    if (part.startsWith(".")) {
      return "Folder names cannot start with a period.";
    }
    if (part.toLowerCase().endsWith(".md")) {
      return "Folder names cannot end with .md.";
    }
  }
  return "";
}

async function submitFolderModal() {
  const value = folderModal.value.trim().replace(/\/+$/, "");
  const error = validateFolderName(value);
  if (error) {
    folderModal.error = error;
    return;
  }
  const newPath = joinPath(folderModal.parent, value);
  try {
    if (folderModal.mode === "create") {
      await createFolder(newPath);
      expanded.value.add(newPath);
      toast.add(getToastOptions("Folder created ✓", "Success", "success"));
    } else {
      const oldPath = folderModal.path;
      await renameFolder(oldPath, newPath);
      remapExpanded(oldPath, newPath);
      moveStoredDrafts(oldPath, newPath);
      followMovedFolder(oldPath, newPath);
      toast.add(getToastOptions("Folder renamed ✓", "Success", "success"));
    }
    saveExpanded();
    isFolderModalVisible.value = false;
    await loadTree();
  } catch (error) {
    const status = error.response?.status;
    if (status === 409) {
      folderModal.error = "A folder with that name already exists.";
    } else if (status === 400) {
      folderModal.error = "That folder name is not valid.";
    } else {
      apiErrorHandler(error, toast);
    }
  }
}

// Folder deletion
function openDeleteFolder(folder) {
  if (folderContainsDirtyNote(folder.path)) {
    dirtyFolderToast();
    return;
  }
  deleteTarget.value = folder;
  isDeleteModalVisible.value = true;
}

async function confirmDeleteFolder() {
  const folder = deleteTarget.value;
  if (!folder) {
    return;
  }
  const activeTitle =
    route.name === "note" && typeof route.params.title === "string"
      ? route.params.title
      : "";
  try {
    await deleteFolder(folder.path, true);
    for (const path of Array.from(expanded.value)) {
      if (path === folder.path || path.startsWith(folder.path + "/")) {
        expanded.value.delete(path);
      }
    }
    saveExpanded();
    if (
      activeTitle === folder.path ||
      activeTitle.startsWith(folder.path + "/")
    ) {
      router.push({ name: "home" });
    }
    toast.add(getToastOptions("Folder deleted ✓", "Success", "success"));
    await loadTree();
  } catch (error) {
    apiErrorHandler(error, toast);
  }
}

// Dragging
function onDragStart(event, row) {
  if (!canModify.value) {
    event.preventDefault();
    return;
  }
  if (row.type === "note" && isDirtyNote(row.note.title)) {
    event.preventDefault();
    dirtyNoteToast();
    return;
  }
  if (row.type === "folder" && folderContainsDirtyNote(row.folder.path)) {
    event.preventDefault();
    dirtyFolderToast();
    return;
  }
  dragItem.value = row;
  dropHint.value = null;
  event.dataTransfer.effectAllowed = "move";
  event.dataTransfer.setData("text/plain", row.key);
}

function onDragEnd() {
  clearDrag();
}

function clearDrag() {
  dragItem.value = null;
  dropHint.value = null;
}

function clearDropHint() {
  dropHint.value = null;
}

function isSameOrDescendant(path, ancestor) {
  return path === ancestor || path.startsWith(ancestor + "/");
}

function onDragOver(event, row) {
  if (!dragItem.value || dragItem.value.key === row.key) {
    dropHint.value = null;
    return;
  }
  event.dataTransfer.dropEffect = "move";
  const rect = event.currentTarget.getBoundingClientRect();
  const ratio = (event.clientY - rect.top) / rect.height;
  const source = dragItem.value;

  if (source.type === "folder") {
    if (row.type !== "folder") {
      dropHint.value = null;
      return;
    }
    if (isSameOrDescendant(row.folder.path, source.folder.path)) {
      dropHint.value = null;
      return;
    }
    if (ratio > 0.3 && ratio < 0.7) {
      dropHint.value = {
        mode: "into-folder",
        rowKey: row.key,
        targetPath: row.folder.path,
      };
    } else {
      dropHint.value = {
        mode: ratio < 0.5 ? "before" : "after",
        rowKey: row.key,
        targetPath: row.folder.path,
        targetTitle: row.folder.path,
      };
    }
    return;
  }

  if (row.type === "folder") {
    dropHint.value = {
      mode: "into-folder",
      rowKey: row.key,
      targetPath: row.folder.path,
    };
    return;
  }
  dropHint.value = {
    mode: ratio < 0.5 ? "before" : "after",
    rowKey: row.key,
    targetPath: row.parent,
    targetTitle: row.note.title,
  };
}

function rowHighlight(row) {
  if (dropHint.value?.rowKey !== row.key) {
    return "";
  }
  return dropHint.value.mode === "into-folder"
    ? "bg-theme-background-elevated ring-1 ring-inset ring-theme-brand"
    : "";
}

// The drop line is kept separate from rowHighlight so the border never
// changes the row height.
function showDropLine(row, position) {
  return dropHint.value?.rowKey === row.key && dropHint.value.mode === position;
}

async function onDrop(event, row) {
  const hint = dropHint.value;
  const source = dragItem.value;
  clearDrag();
  if (!source || !hint || hint.rowKey !== row.key) {
    return;
  }

  if (source.type === "note") {
    if (hint.mode === "into-folder") {
      await moveNoteToFolder(source.note, hint.targetPath);
    } else {
      await moveNoteBeside(source.note, row.note, hint.mode);
    }
    return;
  }

  if (hint.mode === "into-folder") {
    await moveFolderInto(source.folder, hint.targetPath);
  } else {
    await reorderFolder(source.folder, row.folder, hint.mode);
  }
}

async function onRootDrop() {
  const source = dragItem.value;
  clearDrag();
  if (!source) {
    return;
  }
  if (source.type === "note") {
    await moveNoteToFolder(source.note, "");
  } else if (dirname(source.folder.path) !== "") {
    await moveFolderInto(source.folder, "");
  }
}

// Order persistence
async function persistOrder() {
  const order = {};
  function walk(node) {
    order[node.path || ""] = {
      folders: node.folders.map((folder) => folder.path),
      notes: node.notes.map((note) => note.title),
    };
    node.folders.forEach(walk);
  }
  walk(tree.value);
  try {
    await saveSidebarOrder(order);
  } catch (error) {
    apiErrorHandler(error, toast);
    await loadTree();
  }
}

function handleMoveError(error) {
  const status = error.response?.status;
  if (status === 409) {
    toast.add(
      getToastOptions(
        "A note or folder with that name already exists here.",
        "Conflict",
        "error",
      ),
    );
  } else if (status === 404) {
    toast.add(
      getToastOptions(
        "That note or folder no longer exists.",
        "Not Found",
        "error",
      ),
    );
  } else {
    apiErrorHandler(error, toast);
  }
}

function followMovedNote(oldTitle, newTitle) {
  if (route.name === "note" && route.params.title === oldTitle) {
    router.replace({ name: "note", params: { title: newTitle } });
  }
}

function followMovedFolder(oldPath, newPath) {
  const title =
    route.name === "note" && typeof route.params.title === "string"
      ? route.params.title
      : "";
  if (title === oldPath || title.startsWith(oldPath + "/")) {
    const movedTitle = newPath + title.slice(oldPath.length);
    router.replace({ name: "note", params: { title: movedTitle } });
  }
}

async function moveNoteToFolder(note, folderPath) {
  if (dirname(note.title) === folderPath) {
    const node = folderNode(folderPath);
    const index = node.notes.findIndex((item) => item.title === note.title);
    if (index !== -1) {
      const [moved] = node.notes.splice(index, 1);
      node.notes.push(moved);
      await persistOrder();
    }
    return;
  }

  const newTitle = joinPath(folderPath, note.name);
  try {
    await updateNote(note.title, newTitle, undefined);
    moveStoredDrafts(note.title, newTitle);
    await loadTree();
    const node = folderNode(folderPath);
    if (node) {
      const index = node.notes.findIndex((item) => item.title === newTitle);
      if (index !== -1) {
        const [moved] = node.notes.splice(index, 1);
        node.notes.push(moved);
      }
      expanded.value.add(folderPath);
      saveExpanded();
      await persistOrder();
    }
    followMovedNote(note.title, newTitle);
  } catch (error) {
    handleMoveError(error);
    await loadTree();
  }
}

async function moveNoteBeside(note, targetNote, mode) {
  const destination = dirname(targetNote.title);
  if (dirname(note.title) === destination) {
    const node = folderNode(destination);
    const index = node.notes.findIndex((item) => item.title === note.title);
    if (index === -1) {
      return;
    }
    const [moved] = node.notes.splice(index, 1);
    let targetIndex = node.notes.findIndex(
      (item) => item.title === targetNote.title,
    );
    if (targetIndex === -1) {
      targetIndex = node.notes.length;
    } else if (mode === "after") {
      targetIndex += 1;
    }
    node.notes.splice(targetIndex, 0, moved);
    await persistOrder();
    return;
  }

  const newTitle = joinPath(destination, note.name);
  try {
    await updateNote(note.title, newTitle, undefined);
    moveStoredDrafts(note.title, newTitle);
    await loadTree();
    const node = folderNode(destination);
    if (node) {
      const index = node.notes.findIndex((item) => item.title === newTitle);
      if (index !== -1) {
        const [moved] = node.notes.splice(index, 1);
        let targetIndex = node.notes.findIndex(
          (item) => item.title === targetNote.title,
        );
        if (targetIndex === -1) {
          targetIndex = node.notes.length;
        } else if (mode === "after") {
          targetIndex += 1;
        }
        node.notes.splice(targetIndex, 0, moved);
      }
      expanded.value.add(destination);
      saveExpanded();
      await persistOrder();
    }
    followMovedNote(note.title, newTitle);
  } catch (error) {
    handleMoveError(error);
    await loadTree();
  }
}

async function moveFolderInto(folder, targetPath) {
  if (isSameOrDescendant(targetPath, folder.path)) {
    return;
  }
  if (dirname(folder.path) === targetPath) {
    const parent = folderNode(targetPath);
    const index = parent.folders.findIndex((item) => item.path === folder.path);
    if (index !== -1) {
      const [moved] = parent.folders.splice(index, 1);
      parent.folders.push(moved);
      await persistOrder();
    }
    return;
  }

  const newPath = joinPath(targetPath, folder.name);
  try {
    await renameFolder(folder.path, newPath);
    remapExpanded(folder.path, newPath);
    moveStoredDrafts(folder.path, newPath);
    followMovedFolder(folder.path, newPath);
    await loadTree();
    const parent = folderNode(targetPath);
    if (parent) {
      const index = parent.folders.findIndex((item) => item.path === newPath);
      if (index !== -1) {
        const [moved] = parent.folders.splice(index, 1);
        parent.folders.push(moved);
      }
      expanded.value.add(targetPath);
      saveExpanded();
      await persistOrder();
    }
  } catch (error) {
    handleMoveError(error);
    await loadTree();
  }
}

async function reorderFolder(folder, targetFolder, mode) {
  const destination = dirname(targetFolder.path);
  if (isSameOrDescendant(destination, folder.path)) {
    return;
  }
  if (dirname(folder.path) === destination) {
    const parent = folderNode(destination);
    const index = parent.folders.findIndex((item) => item.path === folder.path);
    if (index === -1) {
      return;
    }
    const [moved] = parent.folders.splice(index, 1);
    let targetIndex = parent.folders.findIndex(
      (item) => item.path === targetFolder.path,
    );
    if (targetIndex === -1) {
      targetIndex = parent.folders.length;
    } else if (mode === "after") {
      targetIndex += 1;
    }
    parent.folders.splice(targetIndex, 0, moved);
    await persistOrder();
    return;
  }

  const newPath = joinPath(destination, folder.name);
  try {
    await renameFolder(folder.path, newPath);
    remapExpanded(folder.path, newPath);
    moveStoredDrafts(folder.path, newPath);
    followMovedFolder(folder.path, newPath);
    await loadTree();
    const parent = folderNode(destination);
    if (parent) {
      const index = parent.folders.findIndex((item) => item.path === newPath);
      if (index !== -1) {
        const [moved] = parent.folders.splice(index, 1);
        let targetIndex = parent.folders.findIndex(
          (item) => item.path === targetFolder.path,
        );
        if (targetIndex === -1) {
          targetIndex = parent.folders.length;
        } else if (mode === "after") {
          targetIndex += 1;
        }
        parent.folders.splice(targetIndex, 0, moved);
      }
      expanded.value.add(destination);
      saveExpanded();
      await persistOrder();
    }
  } catch (error) {
    handleMoveError(error);
    await loadTree();
  }
}
</script>
