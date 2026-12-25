/* PDFThai.exe: runs the bundled Python inside this process, so Windows shows
   the program's own name and icon. python313._pth keeps it away from any other
   Python on the computer. */
#include <windows.h>
#include <shellapi.h>
#include <wchar.h>

typedef int (*py_main)(int, wchar_t **);

int WINAPI wWinMain(HINSTANCE inst, HINSTANCE prev, PWSTR line, int show) {
    static wchar_t dir[32768], file[32768], script[32768];
    GetModuleFileNameW(NULL, dir, 32768);
    *wcsrchr(dir, L'\\') = 0;
    swprintf(file, 32768, L"%ls\\python313.dll", dir);
    swprintf(script, 32768, L"%ls\\app\\main.py", dir);
    HMODULE dll = LoadLibraryExW(file, NULL, LOAD_WITH_ALTERED_SEARCH_PATH);
    py_main run = dll ? (py_main)(void *)GetProcAddress(dll, "Py_Main") : NULL;
    if (!run) {
        MessageBoxW(NULL, L"ไฟล์ของโปรแกรมไม่ครบ กรุณาติดตั้งใหม่", L"PDF ไทย", MB_ICONERROR);
        return 1;
    }
    int argc = 0;
    wchar_t **args = CommandLineToArgvW(GetCommandLineW(), &argc);
    wchar_t **argv = HeapAlloc(GetProcessHeap(), HEAP_ZERO_MEMORY, (argc + 2) * sizeof *argv);
    argv[0] = args[0];
    argv[1] = script;
    for (int i = 1; i < argc; i++) argv[i + 1] = args[i];
    return run(argc + 1, argv);
}
