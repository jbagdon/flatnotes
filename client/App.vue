<template>
  <div class="flex h-dvh overflow-hidden print:h-auto print:overflow-visible">
    <NoteSidebar :open="isSidebarOpen" @close="closeSidebar" />
    <div
      class="flex min-h-0 min-w-0 flex-1 flex-col overflow-y-auto print:overflow-visible"
    >
      <LoadingIndicator
        ref="loadingIndicator"
        class="container mx-auto flex h-full w-full flex-col px-2 py-4 print:h-auto print:max-w-full"
      >
        <PrimeToast />
        <SearchModal v-model="isSearchModalVisible" />
        <NavBar
          v-if="showNavBar"
          ref="navBar"
          :class="{ 'print:hidden': route.name == 'note' }"
          :hide-logo="!showNavBarLogo"
          @toggleSearchModal="toggleSearchModal"
          @toggleSidebar="toggleSidebar"
        />
        <RouterView />
      </LoadingIndicator>
    </div>
  </div>
</template>

<script setup>
import Mousetrap from "mousetrap";
import "mousetrap/plugins/global-bind/mousetrap-global-bind";
import { useToast } from "primevue/usetoast";
import { computed, ref } from "vue";
import { RouterView, useRoute } from "vue-router";

import { apiErrorHandler, getConfig } from "./api.js";
import PrimeToast from "./components/PrimeToast.vue";
import { useGlobalStore } from "./globalStore.js";
import { loadTheme } from "./helpers.js";
import NavBar from "./partials/NavBar.vue";
import NoteSidebar from "./partials/NoteSidebar.vue";
import SearchModal from "./partials/SearchModal.vue";
import LoadingIndicator from "./components/LoadingIndicator.vue";
import router from "./router.js";

const globalStore = useGlobalStore();
const isSearchModalVisible = ref(false);
const loadingIndicator = ref();
const navBar = ref();
const route = useRoute();
const toast = useToast();

const storedSidebarState = localStorage.getItem("sidebarOpen");
const isSidebarOpen = ref(
  window.innerWidth < 768
    ? false
    : storedSidebarState === null || storedSidebarState === "true",
);

function setSidebarOpen(open) {
  isSidebarOpen.value = open;
  localStorage.setItem("sidebarOpen", String(open));
}

function toggleSidebar() {
  setSidebarOpen(!isSidebarOpen.value);
}

function closeSidebar() {
  setSidebarOpen(false);
}

// '/' to search
Mousetrap.bind("/", () => {
  if (route.name !== "login") {
    toggleSearchModal();
    return false;
  }
});

// 'CTRL + ALT/OPT + N' to create new note
Mousetrap.bindGlobal("ctrl+alt+n", () => {
  if (route.name !== "login") {
    router.push({ name: "new" });
    return false;
  }
});

// 'CTRL + ALT/OPT + H' to go to home
Mousetrap.bindGlobal("ctrl+alt+h", () => {
  if (route.name !== "login") {
    router.push({ name: "home" });
    return false;
  }
});

getConfig()
  .then((data) => {
    globalStore.config = data;
    loadingIndicator.value.setLoaded();
  })
  .catch((error) => {
    apiErrorHandler(error, toast);
    loadingIndicator.value.setFailed();
  });

const showNavBar = computed(() => {
  return route.name !== "login";
});

const showNavBarLogo = computed(() => {
  return route.name !== "home";
});

function toggleSearchModal() {
  isSearchModalVisible.value = !isSearchModalVisible.value;
}

loadTheme();
</script>
