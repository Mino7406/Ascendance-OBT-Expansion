// Proxy winmm.dll (sets the Steam Input manifest)
//
// Problem: the game takes gamepad input only through Steam Input, and Steam looks for the button definitions (the action
//          manifest) only in the install folder of the main game (2246340). Without the main game installed, pads do nothing.
// Fix:     as soon as the game has started the Steam API, call SetInputActionManifestFilePath with
//          actionManifest\steam_input_manifest.vdf of the game folder (the beta).
//
// Why winmm: with a proxy steam_api64.dll the game crashes at once (forwarded exports and jump stubs alike, checked on
// 2026-12-18). So steam_api64.dll stays as it is. This DLL takes the place of winmm.dll, which the game imports and which
// is not one of the KnownDLLs, and calls the real Steam API.
// The winmm exports go on to System32\winmm.dll through the jump code in stubs.c (made by gen_stubs.py).
#include <windows.h>
#include <stdarg.h>
#include <stdio.h>

#include "stubs.c"

typedef int (__cdecl *PFN_GetUser)(void);
typedef void *(__cdecl *PFN_FindIface)(int hUser, const char *ver);
typedef unsigned char (__cdecl *PFN_SetManifest)(void *self, const char *path);

static HMODULE g_real;
static char g_dir[MAX_PATH];
static char g_manifest[MAX_PATH];

static void LogLine(const char *fmt, ...) {
    char path[MAX_PATH];
    _snprintf(path, sizeof(path), "%ssteam_input_fix.log", g_dir);
    FILE *f = fopen(path, "a");
    if (!f) return;
    SYSTEMTIME t; GetLocalTime(&t);
    fprintf(f, "[%04d-%02d-%02d %02d:%02d:%02d.%03d] ", t.wYear, t.wMonth, t.wDay, t.wHour, t.wMinute, t.wSecond, t.wMilliseconds);
    va_list ap; va_start(ap, fmt); vfprintf(f, fmt, ap); va_end(ap);
    fputc('\n', f);
    fclose(f);
}

// Wait until the game has finished SteamAPI_Init, then set the manifest (3 minutes at most)
static DWORD WINAPI Worker(LPVOID p) {
    (void)p;
    if (GetFileAttributesA(g_manifest) == INVALID_FILE_ATTRIBUTES) {
        LogLine("manifest not found: %s", g_manifest);
        return 0;
    }
    DWORD start = GetTickCount();
    while (GetTickCount() - start < 180000) {
        HMODULE sa = GetModuleHandleA("steam_api64.dll");
        if (sa) {
            PFN_GetUser getUser = (PFN_GetUser)GetProcAddress(sa, "SteamAPI_GetHSteamUser");
            PFN_FindIface find = (PFN_FindIface)GetProcAddress(sa, "SteamInternal_FindOrCreateUserInterface");
            PFN_SetManifest set = (PFN_SetManifest)GetProcAddress(sa, "SteamAPI_ISteamInput_SetInputActionManifestFilePath");
            if (!getUser || !find || !set) { LogLine("steam_api64 exports missing"); return 0; }
            int user = getUser();
            if (user) {
                void *input = find(user, "SteamInput006");
                if (!input) { LogLine("SteamInput006 not available"); return 0; }
                unsigned char ok = set(input, g_manifest);
                LogLine("SetInputActionManifestFilePath -> %d (%lu ms after load)", ok, GetTickCount() - start);
                return 0;
            }
        }
        Sleep(1);
    }
    LogLine("timed out waiting for SteamAPI_Init");
    return 0;
}

BOOL WINAPI DllMain(HINSTANCE h, DWORD reason, LPVOID r) {
    (void)r;
    if (reason == DLL_PROCESS_ATTACH) {
        DisableThreadLibraryCalls(h);
        DWORD n = GetModuleFileNameA(h, g_dir, MAX_PATH);
        while (n > 0 && g_dir[n - 1] != '\\' && g_dir[n - 1] != '/') n--;
        g_dir[n] = 0;
        _snprintf(g_manifest, sizeof(g_manifest), "%sactionManifest\\steam_input_manifest.vdf", g_dir);

        char sys[MAX_PATH];
        UINT k = GetSystemDirectoryA(sys, MAX_PATH);
        _snprintf(sys + k, MAX_PATH - k, "\\winmm.dll");
        g_real = LoadLibraryA(sys);
        if (!g_real) return FALSE;
        int missing = 0;
        for (int i = 0; i < STUB_COUNT; i++) {
            LPCSTR key = g_stubNames[i].name ? g_stubNames[i].name : (LPCSTR)(ULONG_PTR)g_stubNames[i].ordinal;
            g_stubTbl[i] = (void *)GetProcAddress(g_real, key);
            if (!g_stubTbl[i]) missing++;
        }
        LogLine("loaded (manifest: %s, winmm missing: %d)", g_manifest, missing);
        HANDLE t = CreateThread(NULL, 0, Worker, NULL, 0, NULL);
        if (t) CloseHandle(t);
    }
    return TRUE;
}
