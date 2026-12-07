import { defineStore } from "pinia";
import { ref } from "vue";

export const useGlobalStore = defineStore("global", () => {
  const config = ref({});
  // The title of the note that currently has unsaved changes, if any.
  const dirtyNoteTitle = ref("");

  return { config, dirtyNoteTitle };
});
