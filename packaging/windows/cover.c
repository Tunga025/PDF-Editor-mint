/* cover.dll: how the installer looks. NSIS does the work and says what stands where; this draws the blue cover with the
   letter of the logo, whose cursor grows as the program is installed, and gives the controls their font and colours.

   Places are dots at 100 %; they grow with the scale that the person has set in Windows. */
#include <windows.h>
#include <shlwapi.h>
#include <usp10.h>
#include <wchar.h>

enum { WIDE = 720, HIGH = 466, COVER = 268, EDGE = 32, BUTTONS_AT = 402, BUTTON_HIGH = 40, BETWEEN = 10 };
enum { BLUE = 0x2b3fae, DEEP = 0x22338f, PRESSED = 0x1b2a78, MINT = 0x45d6a4, WHITE = 0xffffff, INK = 0x1f2a33, SOFT = 0x46545c, LINE = 0xb5c0bc, DIVIDER = 0xd3dad7,
       HOVER = 0xeef2f0, PALE = 0xdfe4fb };
enum { FINE = 4 };  /* shapes are drawn this many times larger and then made smaller, which gives them smooth edges */
enum { NEXT = 1, CANCEL = 2, BACK = 3, PAGE_AREA = 1018 };  /* the numbers that NSIS gives its controls */
enum { PLAIN, MAIN, CHECK, WORDS };                         /* the kinds of controls that are drawn here */

#define REGULAR L"IBM Plex Sans Thai Looped"
#define SPARE L"Leelawadee UI"

/* ---- what NSIS hands to a plugin ---- */

typedef struct Text { struct Text *next; wchar_t text[1]; } Text;
typedef UINT_PTR (*Callback)(int);
typedef struct { void *flags; void *run; void *check_name; int (__stdcall *stay)(HMODULE, Callback); } Extra;
#define EXPORTED(name) __declspec(dllexport) void name(HWND parent, int size, wchar_t *variables, Text **stack, Extra *extra)

static HINSTANCE self;
static HWND window, cover;
static HBITMAP cover_picture;
static int dots = 96, filled, text_size;
static wchar_t *fonts[2], *name, *label, *maker, semibold[LF_FACESIZE];
static struct { HWND heading, step; wchar_t *sorry, *advice, *close; } on_failure;

static wchar_t *taken(Text **stack) {
    static wchar_t none[1];
    Text *top = *stack;
    if (!top) return none;
    wchar_t *text = HeapAlloc(GetProcessHeap(), HEAP_ZERO_MEMORY, (text_size + 1) * sizeof *text);
    lstrcpynW(text, top->text, text_size);
    *stack = top->next;
    GlobalFree(top);
    return text;
}

static int number(Text **stack) { return (int)wcstol(taken(stack), NULL, 0); }
static HWND handle(Text **stack) { return (HWND)(INT_PTR)number(stack); }

static void give(Text **stack, HWND what) {
    Text *top = GlobalAlloc(GPTR, sizeof *top + text_size * sizeof(wchar_t));
    wsprintfW(top->text, L"%d", (int)(INT_PTR)what);
    top->next = *stack;
    *stack = top;
}

/* ---- drawing ---- */

static int scaled(int length) { return MulDiv(length, dots, 96); }
static COLORREF gdi(int color) { return RGB(color >> 16, color >> 8 & 255, color & 255); }

static void fill_box(HDC dc, int x, int y, int wide, int high, int color) {
    RECT box = {x, y, x + wide, y + high};
    HBRUSH brush = CreateSolidBrush(gdi(color));
    FillRect(dc, &box, brush);
    DeleteObject(brush);
}

typedef struct { HDC dc; int wide, high; DWORD *dots; HGDIOBJ before; } Canvas;

static Canvas new_canvas(int wide, int high) {
    BITMAPINFO info = {{sizeof info.bmiHeader, wide, -high, 1, 32}};
    Canvas canvas = {CreateCompatibleDC(NULL), wide, high};
    canvas.before = SelectObject(canvas.dc, CreateDIBSection(NULL, &info, DIB_RGB_COLORS, (void **)&canvas.dots, NULL, 0));
    return canvas;
}

/* Returns the picture; whoever asks for it deletes it. */
static HBITMAP take_picture(Canvas canvas) {
    HBITMAP picture = SelectObject(canvas.dc, canvas.before);
    DeleteDC(canvas.dc);
    return picture;
}

static DWORD average(const DWORD *dots, int row) {
    int red = 0, green = 0, blue = 0, count = FINE * FINE;
    for (int n = 0; n < count; n++) {
        DWORD dot = dots[n / FINE * row + n % FINE];
        red += dot >> 16 & 255, green += dot >> 8 & 255, blue += dot & 255;
    }
    return red / count << 16 | green / count << 8 | blue / count;
}

/* Puts a canvas that is FINE times as large at the top left of dc. */
static void put_smooth(HDC dc, Canvas fine) {
    Canvas small = new_canvas(fine.wide / FINE, fine.high / FINE);
    GdiFlush();
    for (int n = 0; n < small.wide * small.high; n++)
        small.dots[n] = average(fine.dots + n / small.wide * FINE * fine.wide + n % small.wide * FINE, fine.wide);
    BitBlt(dc, 0, 0, small.wide, small.high, small.dc, 0, 0, SRCCOPY);
    DeleteObject(take_picture(small));
    DeleteObject(take_picture(fine));
}

/* A round box inside the canvas, as far from its edges as inset says. */
static void fill_round(Canvas fine, int inset, int round, int color) {
    HBRUSH brush = CreateSolidBrush(gdi(color));
    HGDIOBJ before = SelectObject(fine.dc, brush), pen = SelectObject(fine.dc, GetStockObject(NULL_PEN));
    int in = inset * FINE, corner = 2 * round * FINE;
    RoundRect(fine.dc, in, in, fine.wide - in + 1, fine.high - in + 1, corner, corner);
    SelectObject(fine.dc, pen);
    SelectObject(fine.dc, before);
    DeleteObject(brush);
}

typedef float REAL;

/* The outline of the letter as a font has it: a line has one point, a curve a control point and its end. */
static const REAL letter[][4] = {
    {0, 102.8f}, {1.8f, 79.8f, 11.1f, 60.7f}, {20.4f, 41.7f, 36.1f, 28.1f}, {51.9f, 14.6f, 73.4f, 7.3f}, {94.9f, 0, 120.1f, 0},
    {146.7f, 0, 167.8f, 7.1f}, {188.8f, 14.2f, 203.5f, 27.5f}, {218.1f, 40.8f, 225.8f, 59.6f}, {233.6f, 78.5f, 233.6f, 101.5f},
    {233.6f, 250}, {176.9f, 250}, {176.9f, 109}, {176.9f, 78.5f, 161.3f, 62.1f}, {145.8f, 45.7f, 116.6f, 45.7f},
    {93.5f, 45.7f, 76.5f, 55.6f}, {59.4f, 65.6f, 52.7f, 81.6f}, {70, 88.2f}, {84.2f, 93.5f, 89.5f, 100.6f},
    {94.9f, 107.7f, 94.9f, 121.9f}, {94.9f, 250}, {38.1f, 250}};

static POINT between(POINT from, POINT to) { return (POINT){from.x + (to.x - from.x) * 2 / 3, from.y + (to.y - from.y) * 2 / 3}; }

static void draw_letter(HDC dc, int left, int top, REAL scale, int color) {
    HBRUSH brush = CreateSolidBrush(gdi(color));
    HGDIOBJ before = SelectObject(dc, brush);
    POINT at = {left + 38.1f * scale, top + 118.4f * scale};
    SetPolyFillMode(dc, WINDING);
    BeginPath(dc);
    MoveToEx(dc, at.x, at.y, NULL);
    for (size_t n = 0; n < sizeof letter / sizeof *letter; n++) {
        const REAL *to = letter[n];
        BOOL is_curve = to[2] != 0 || to[3] != 0;
        POINT first = {left + to[0] * scale, top + to[1] * scale}, end = {left + to[2] * scale, top + to[3] * scale};
        if (!is_curve) end = first;
        POINT curve[] = {between(at, first), between(end, first), end};
        if (is_curve) PolyBezierTo(dc, curve, 3);
        else LineTo(dc, end.x, end.y);
        at = end;
    }
    CloseFigure(dc);
    EndPath(dc);
    FillPath(dc);
    SelectObject(dc, before);
    DeleteObject(brush);
}

static int CALLBACK note_found(const LOGFONTW *font, const TEXTMETRICW *metric, DWORD type, LPARAM found) {
    *(BOOL *)found = TRUE;
    return 0;
}

static BOOL has_font(const wchar_t *face) {
    LOGFONTW wanted = {.lfCharSet = DEFAULT_CHARSET};
    BOOL found = FALSE;
    HDC dc = GetDC(NULL);
    lstrcpynW(wanted.lfFaceName, face, LF_FACESIZE);
    EnumFontFamiliesExW(dc, &wanted, note_found, (LPARAM)&found, 0);
    ReleaseDC(NULL, dc);
    return found;
}

static HFONT font(int size, BOOL is_bold) {
    const wchar_t *face = has_font(REGULAR) ? REGULAR : SPARE;
    BOOL has_own_bold = is_bold && *semibold && has_font(semibold);
    return CreateFontW(-scaled(size), 0, 0, 0, is_bold && !has_own_bold ? FW_SEMIBOLD : FW_NORMAL, 0, 0, 0, DEFAULT_CHARSET, 0, 0,
                       CLEARTYPE_QUALITY, 0, has_own_bold ? semibold : face);
}

/* Windows' own text library sets the marks above and below Thai letters, which plain TextOut leaves to chance. */
static SCRIPT_STRING_ANALYSIS analysed(HDC dc, const wchar_t *text, int length) {
    SCRIPT_STRING_ANALYSIS done = NULL;
    HRESULT failed = length ? ScriptStringAnalyse(dc, text, length, length * 3 / 2 + 16, -1, SSA_GLYPHS | SSA_FALLBACK, 0, NULL, NULL,
                                                  NULL, NULL, NULL, &done) : E_FAIL;
    return FAILED(failed) ? NULL : done;
}

static SIZE size_of(HDC dc, const wchar_t *text, int length) {
    SIZE size;
    SCRIPT_STRING_ANALYSIS line = analysed(dc, text, length);
    GetTextExtentPoint32W(dc, text, length, &size);
    if (!line) return size;
    size = *ScriptString_pSize(line);
    ScriptStringFree(&line);
    return size;
}

static void write_line(HDC dc, const wchar_t *text, int length, int x, int y) {
    SCRIPT_STRING_ANALYSIS line = analysed(dc, text, length);
    if (!line) {
        TextOutW(dc, x, y, text, length);
        return;
    }
    ScriptStringOut(line, x, y, 0, NULL, 0, 0, FALSE);
    ScriptStringFree(&line);
}

typedef struct { int size, color, line; BOOL is_bold, is_centered; } Style;

/* How wide a line is. */
static int width_of(const wchar_t *text, Style style) {
    HFONT own = font(style.size, style.is_bold);
    HDC dc = CreateCompatibleDC(NULL);
    HGDIOBJ before = SelectObject(dc, own);
    int wide = size_of(dc, text, lstrlenW(text)).cx;
    SelectObject(dc, before);
    DeleteDC(dc);
    DeleteObject(own);
    return wide;
}

/* Writes the lines of a text one under the other, from the top of the box. Every line is as high as the style says. */
static void write_text(HDC dc, const wchar_t *text, RECT box, Style style) {
    HFONT own = font(style.size, style.is_bold);
    HGDIOBJ before = SelectObject(dc, own);
    SetBkMode(dc, TRANSPARENT);
    SetTextColor(dc, gdi(style.color));
    for (int y = box.top; ; y += style.line) {
        int length = wcscspn(text, L"\n");
        SIZE size = size_of(dc, text, length);
        int x = style.is_centered ? (box.left + box.right - size.cx) / 2 : box.left;
        write_line(dc, text, length, x, y + (style.line - size.cy) / 2);
        if (!text[length]) break;
        text += length + 1;
    }
    SelectObject(dc, before);
    DeleteObject(own);
}

/* Calls draw with a picture in memory first, so that nothing flickers. */
static void paint(HWND what, void (*draw)(HWND, HDC, RECT)) {
    PAINTSTRUCT info;
    RECT area;
    HDC screen = BeginPaint(what, &info), dc = CreateCompatibleDC(screen);
    GetClientRect(what, &area);
    HBITMAP picture = CreateCompatibleBitmap(screen, area.right, area.bottom);
    HGDIOBJ before = SelectObject(dc, picture);
    draw(what, dc, area);
    BitBlt(screen, 0, 0, area.right, area.bottom, dc, 0, 0, SRCCOPY);
    SelectObject(dc, before);
    DeleteObject(picture);
    DeleteDC(dc);
    EndPaint(what, &info);
}

/* ---- the cover ---- */

static void draw_cover_picture(int wide, int high) {
    HDC screen = GetDC(cover), dc = CreateCompatibleDC(screen);
    HGDIOBJ before = SelectObject(dc, cover_picture = CreateCompatibleBitmap(screen, wide, high));
    Canvas fine = new_canvas(wide * FINE, high * FINE);
    int tall = scaled(300) * FINE;
    fill_box(fine.dc, 0, 0, fine.wide, fine.high, BLUE);
    draw_letter(fine.dc, scaled(-76) * FINE, fine.high - tall, tall / 250.0f, WHITE);
    put_smooth(dc, fine);
    write_text(dc, name, (RECT){scaled(26), scaled(22), wide}, (Style){19, WHITE, scaled(28), TRUE});
    write_text(dc, label, (RECT){scaled(26), scaled(50), wide}, (Style){13, PALE, scaled(18)});
    write_text(dc, maker, (RECT){scaled(26), scaled(68), wide}, (Style){13, PALE, scaled(18)});
    SelectObject(dc, before);
    DeleteDC(dc);
    ReleaseDC(cover, screen);
}

static void draw_cover(HWND what, HDC dc, RECT area) {
    int cursor = scaled(300), done = MulDiv(cursor, filled, 100), x = scaled(COVER - 26 - 18), wide = scaled(18);
    HDC picture = CreateCompatibleDC(dc);
    if (!cover_picture) draw_cover_picture(area.right, area.bottom);
    HGDIOBJ before = SelectObject(picture, cover_picture);
    BitBlt(dc, 0, 0, area.right, area.bottom, picture, 0, 0, SRCCOPY);
    SelectObject(picture, before);
    DeleteDC(picture);
    fill_box(dc, x, area.bottom - cursor, wide, cursor, DEEP);
    fill_box(dc, x, area.bottom - done, wide, done, MINT);
}

static LRESULT CALLBACK cover_events(HWND what, UINT event, WPARAM w, LPARAM l) {
    if (event == WM_ERASEBKGND) return 1;
    if (event != WM_PAINT) return DefWindowProcW(what, event, w, l);
    paint(what, draw_cover);
    return 0;
}

/* ---- buttons, the check box and texts ---- */

typedef struct { WNDPROC before; int kind; Style style; BOOL is_under_mouse; } Dress;
#define DRESS L"cover"

static BOOL shows_focus(HWND what) {
    return GetFocus() == what && !(SendMessageW(what, WM_QUERYUISTATE, 0, 0) & UISF_HIDEFOCUS);
}

static void draw_button(HWND what, HDC dc, RECT area) {
    Dress *dress = GetPropW(what, DRESS);
    BOOL is_main = dress->kind == MAIN, is_down = SendMessageW(what, BM_GETSTATE, 0, 0) & BST_PUSHED, has_focus = shows_focus(what);
    int border = is_main ? BLUE : LINE, inside = is_main ? BLUE : WHITE, thick = max(1, scaled(1)), round = scaled(4);
    Canvas fine = new_canvas(area.right * FINE, area.bottom * FINE);
    wchar_t text[200];
    if (dress->is_under_mouse) inside = is_main ? DEEP : HOVER;
    if (is_down) inside = is_main ? PRESSED : LINE;
    if (has_focus && !is_main) border = BLUE, thick = scaled(2);
    fill_box(fine.dc, 0, 0, fine.wide, fine.high, WHITE);
    fill_round(fine, 0, round, border);
    if (has_focus && is_main) {
        fill_round(fine, scaled(2), round, WHITE);
        thick = scaled(2) + max(1, scaled(1));
    }
    fill_round(fine, thick, round - 1, inside);
    put_smooth(dc, fine);
    GetWindowTextW(what, text, 200);
    dress->style.line = area.bottom;
    write_text(dc, text, area, dress->style);
}

static void draw_tick(Canvas fine) {
    HPEN pen = CreatePen(PS_SOLID, fine.wide / 8, gdi(WHITE));
    HGDIOBJ before = SelectObject(fine.dc, pen);
    POINT tick[] = {{fine.wide * 25 / 100, fine.high * 52 / 100}, {fine.wide * 43 / 100, fine.high * 70 / 100}, {fine.wide * 76 / 100, fine.high * 32 / 100}};
    Polyline(fine.dc, tick, 3);
    SelectObject(fine.dc, before);
    DeleteObject(pen);
}

static void draw_check(HWND what, HDC dc, RECT area) {
    Dress *dress = GetPropW(what, DRESS);
    BOOL is_checked = SendMessageW(what, BM_GETCHECK, 0, 0) == BST_CHECKED;
    int side = scaled(18), top = (area.bottom - side) / 2, border = is_checked || shows_focus(what) ? BLUE : SOFT;
    Canvas fine = new_canvas(side * FINE, side * FINE);
    wchar_t text[200];
    fill_box(dc, 0, 0, area.right, area.bottom, WHITE);
    fill_box(fine.dc, 0, 0, fine.wide, fine.high, WHITE);
    fill_round(fine, 0, scaled(3), border);
    if (!is_checked) fill_round(fine, max(1, scaled(1)), scaled(2), dress->is_under_mouse ? HOVER : WHITE);
    if (is_checked) draw_tick(fine);
    SetViewportOrgEx(dc, 0, top, NULL);
    put_smooth(dc, fine);
    SetViewportOrgEx(dc, 0, 0, NULL);
    GetWindowTextW(what, text, 200);
    area.left = side + scaled(8);
    dress->style.line = area.bottom;
    write_text(dc, text, area, dress->style);
    if (!shows_focus(what)) return;
    area.left -= scaled(4), area.right = area.left + width_of(text, dress->style) + scaled(8);
    SetTextColor(dc, 0);
    DrawFocusRect(dc, &area);
}

/* A path that is too long is cut in the middle. */
static void draw_words(HWND what, HDC dc, RECT area) {
    Dress *dress = GetPropW(what, DRESS);
    wchar_t text[1024];
    HFONT own = font(dress->style.size, dress->style.is_bold);
    HGDIOBJ before = SelectObject(dc, own);
    GetWindowTextW(what, text, 1024);
    if (text[0] && text[1] == L':' && lstrlenW(text) < MAX_PATH) PathCompactPathW(dc, text, area.right);
    SelectObject(dc, before);
    DeleteObject(own);
    fill_box(dc, 0, 0, area.right, area.bottom, WHITE);
    write_text(dc, text, area, dress->style);
}

static void (*const drawers[])(HWND, HDC, RECT) = {[PLAIN] = draw_button, [MAIN] = draw_button, [CHECK] = draw_check, [WORDS] = draw_words};

static int place_button(int id, const wchar_t *text, int right);

/* Leaves room for the buttons below the page, or gives it the whole height. */
static void fit_page(HWND page, BOOL has_buttons) {
    SetWindowPos(page, NULL, scaled(COVER), 0, scaled(WIDE - COVER), scaled(has_buttons ? BUTTONS_AT : HIGH), SWP_NOZORDER);
    EnableMenuItem(GetSystemMenu(window, FALSE), SC_CLOSE, has_buttons ? MF_ENABLED : MF_GRAYED);  /* NSIS leaves it grey after its work */
}

static void say_that_it_failed(void) {
    HWND heading = on_failure.heading;
    on_failure.heading = NULL;
    SetWindowTextW(heading, on_failure.sorry);
    SetWindowTextW(on_failure.step, on_failure.advice);
    fit_page(GetParent(heading), TRUE);
    place_button(CANCEL, on_failure.close, scaled(WIDE - EDGE));
}

static LRESULT CALLBACK control_events(HWND what, UINT event, WPARAM w, LPARAM l) {
    Dress *dress = GetPropW(what, DRESS);
    WNDPROC before = dress->before;
    if (event == WM_ERASEBKGND) return 1;
    if (event == WM_PAINT) {
        paint(what, drawers[dress->kind]);
        return 0;
    }
    if (event == WM_MOUSEMOVE && !dress->is_under_mouse) {
        TRACKMOUSEEVENT leave = {sizeof leave, TME_LEAVE, what, 0};
        dress->is_under_mouse = TrackMouseEvent(&leave);
        InvalidateRect(what, NULL, FALSE);
    }
    if (event == WM_MOUSELEAVE) dress->is_under_mouse = FALSE;
    if (event == WM_NCDESTROY) {
        RemovePropW(what, DRESS);
        HeapFree(GetProcessHeap(), 0, dress);
        return CallWindowProcW(before, what, event, w, l);
    }
    LRESULT answer = CallWindowProcW(before, what, event, w, l);
    /* NSIS turns its cancel button on again when it had to give up. */
    if (event == WM_ENABLE && w && on_failure.heading && what == GetDlgItem(window, CANCEL)) say_that_it_failed();
    switch (event) {  /* here Windows has drawn the control its own way */
        case BM_SETSTATE: case BM_SETCHECK: case BM_SETSTYLE: case WM_SETTEXT: case WM_ENABLE: case WM_SETFOCUS: case WM_KILLFOCUS:
        case WM_MOUSELEAVE: case WM_UPDATEUISTATE: case WM_LBUTTONDOWN: case WM_LBUTTONUP: case WM_CAPTURECHANGED:
            InvalidateRect(what, NULL, FALSE);
    }
    return answer;
}

static Style style_of(int kind) { return (Style){15, kind == MAIN ? WHITE : INK, 0, kind == MAIN, kind != CHECK}; }

static void dress_up(HWND what, int kind, Style style) {
    Dress *dress = HeapAlloc(GetProcessHeap(), HEAP_ZERO_MEMORY, sizeof *dress);
    dress->kind = kind, dress->style = style;
    dress->before = (WNDPROC)GetWindowLongPtrW(what, GWLP_WNDPROC);
    SetPropW(what, DRESS, dress);
    SetWindowLongPtrW(what, GWLP_WNDPROC, (LONG_PTR)control_events);
}

/* Puts one of the two buttons below the page, so that it ends at right. Returns where the next one ends. */
static int place_button(int id, const wchar_t *text, int right) {
    HWND button = GetDlgItem(window, id);
    BOOL is_main = id == NEXT;
    int wide = width_of(text, style_of(is_main ? MAIN : PLAIN)) + scaled(is_main ? 50 : 42);
    if (!*text) {
        ShowWindow(button, SW_HIDE);
        return right;
    }
    SetWindowTextW(button, text);
    SetWindowPos(button, HWND_TOP, right - wide, scaled(BUTTONS_AT), wide, scaled(BUTTON_HIGH), SWP_SHOWWINDOW | SWP_NOACTIVATE);
    EnableWindow(button, TRUE);
    return right - wide - scaled(BETWEEN);
}

/* ---- pages ---- */

static HBRUSH white(void) { return GetStockObject(WHITE_BRUSH); }

static LRESULT CALLBACK page_events(HWND what, UINT event, WPARAM w, LPARAM l) {
    WNDPROC before = GetPropW(what, DRESS);
    if (event == WM_ERASEBKGND) {
        RECT area;
        GetClientRect(what, &area);
        return FillRect((HDC)w, &area, white());
    }
    if (event == WM_CTLCOLORDLG) return (LRESULT)white();
    if (event == WM_NCDESTROY) RemovePropW(what, DRESS);
    return CallWindowProcW(before, what, event, w, l);
}

static void take_over(HWND page) {
    SetPropW(page, DRESS, (HANDLE)GetWindowLongPtrW(page, GWLP_WNDPROC));
    SetWindowLongPtrW(page, GWLP_WNDPROC, (LONG_PTR)page_events);
}

/* The largest scale, up to the one set in Windows, at which the window with its frame leaves the taskbar free. */
static int fitting_dots(int wanted, RECT frame, RECT desk) {
    int wide = desk.right - desk.left - (frame.right - frame.left), high = desk.bottom - desk.top - (frame.bottom - frame.top);
    return min(wanted, min(wide * 96 / WIDE, high * 96 / HIGH));
}

/* Handed to NSIS, which then keeps this library loaded between the calls. */
static UINT_PTR stay(int what) { return 0; }

/* open FONT BOLD_FONT NAME_OF_THE_BOLD_FONT NAME VERSION MAKER: the last three stand on the cover. Call it in .onGUIInit. */

EXPORTED(open) {
    HDC screen = GetDC(NULL);
    WNDCLASSW kind = {.lpfnWndProc = cover_events, .hInstance = self, .lpszClassName = L"MintCover"};
    WNDCLASSW line = {.lpfnWndProc = DefWindowProcW, .hInstance = self, .lpszClassName = L"MintLine", .hbrBackground = CreateSolidBrush(gdi(DIVIDER))};
    RECT box, desk, frame = {0};
    text_size = size;
    window = parent;
    extra->stay(self, stay);
    SystemParametersInfoW(SPI_GETWORKAREA, 0, &desk, 0);
    AdjustWindowRectEx(&frame, GetWindowLongW(parent, GWL_STYLE), FALSE, GetWindowLongW(parent, GWL_EXSTYLE));
    dots = fitting_dots(GetDeviceCaps(screen, LOGPIXELSX), frame, desk);
    ReleaseDC(NULL, screen);
    for (int n = 0; n < 2; n++) AddFontResourceExW(fonts[n] = taken(stack), FR_PRIVATE, NULL);
    lstrcpynW(semibold, taken(stack), LF_FACESIZE);
    name = taken(stack), label = taken(stack), maker = taken(stack);

    SetRect(&box, 0, 0, scaled(WIDE), scaled(HIGH));
    AdjustWindowRectEx(&box, GetWindowLongW(parent, GWL_STYLE), FALSE, GetWindowLongW(parent, GWL_EXSTYLE));
    OffsetRect(&box, (desk.left + desk.right - box.left - box.right) / 2, max(desk.top - box.top, (desk.top + desk.bottom - box.top - box.bottom) / 2));
    SetWindowPos(parent, NULL, box.left, box.top, box.right - box.left, box.bottom - box.top, SWP_NOZORDER);
    for (HWND child = GetWindow(parent, GW_CHILD); child; child = GetWindow(child, GW_HWNDNEXT)) ShowWindow(child, SW_HIDE);
    SetWindowPos(GetDlgItem(parent, PAGE_AREA), NULL, scaled(COVER), 0, scaled(WIDE - COVER), scaled(BUTTONS_AT), SWP_NOZORDER);
    SetWindowPos(GetDlgItem(parent, BACK), NULL, -5000, 0, 0, 0, SWP_NOZORDER);
    take_over(parent);
    dress_up(GetDlgItem(parent, NEXT), MAIN, style_of(MAIN));
    dress_up(GetDlgItem(parent, CANCEL), PLAIN, style_of(PLAIN));
    RegisterClassW(&kind);
    RegisterClassW(&line);
    cover = CreateWindowExW(0, kind.lpszClassName, NULL, WS_CHILD | WS_VISIBLE, 0, 0, scaled(COVER), scaled(HIGH), parent, NULL, self, NULL);
}

/* close: lets go of the font files, so that Windows can delete them. Call it in .onGUIEnd. */
EXPORTED(close) {
    for (int n = 0; n < 2; n++) RemoveFontResourceExW(fonts[n], FR_PRIVATE, NULL);
}

/* page WINDOW, MAIN BUTTON, OTHER BUTTON: empties the window of a page. A button without words is not shown. */
EXPORTED(page) {
    HWND page = handle(stack);
    for (HWND child = GetWindow(page, GW_CHILD); child; child = GetWindow(child, GW_HWNDNEXT)) ShowWindow(child, SW_HIDE);
    if (!GetPropW(page, DRESS)) take_over(page);
    wchar_t *main_button = taken(stack), *other_button = taken(stack);
    fit_page(page, *main_button);
    place_button(CANCEL, other_button, place_button(NEXT, main_button, scaled(WIDE - EDGE)));
}

/* text PAGE X Y WIDTH LINES LINE_HEIGHT SIZE IS_BOLD COLOR TEXT: returns the control. */
EXPORTED(text) {
    HWND page = handle(stack);
    int x = number(stack), y = number(stack), wide = number(stack), lines = number(stack), high = number(stack);
    Style style = {.size = number(stack), .line = scaled(high)};
    style.is_bold = number(stack);
    style.color = number(stack);
    HWND control = CreateWindowExW(0, L"STATIC", taken(stack), WS_CHILD | WS_VISIBLE | SS_NOPREFIX, scaled(x), scaled(y), scaled(wide),
                                   lines * style.line, page, NULL, self, NULL);
    dress_up(control, WORDS, style);
    give(stack, control);
}

/* line PAGE X Y WIDTH */
EXPORTED(line) {
    HWND page = handle(stack);
    int x = number(stack), y = number(stack), wide = number(stack);
    CreateWindowExW(0, L"MintLine", NULL, WS_CHILD | WS_VISIBLE, scaled(x), scaled(y), scaled(wide), max(1, scaled(1)), page, NULL, self, NULL);
}

/* dress CONTROL KIND X Y WIDTH HEIGHT: a control that nsDialogs has made. */
EXPORTED(dress) {
    HWND control = handle(stack);
    int kind = number(stack), x = number(stack), y = number(stack), wide = number(stack), high = number(stack);
    SetWindowPos(control, NULL, scaled(x), scaled(y), scaled(wide), scaled(high), SWP_NOZORDER);
    dress_up(control, kind, style_of(kind));
}

/* fill PERCENT: how far the cursor on the cover has grown. */
EXPORTED(fill) {
    filled = number(stack);
    RECT cursor = {scaled(COVER - 26 - 18), 0, scaled(COVER - 26), scaled(HIGH)};
    InvalidateRect(cover, &cursor, FALSE);
    UpdateWindow(cover);
}

/* failing HEADING STEP TEXT TEXT BUTTON: what these two controls and the button say when NSIS has to give up. */
EXPORTED(failing) {
    on_failure.heading = handle(stack), on_failure.step = handle(stack);
    on_failure.sorry = taken(stack), on_failure.advice = taken(stack), on_failure.close = taken(stack);
}

/* done: all went well. */
EXPORTED(done) { on_failure.heading = NULL; }

BOOL WINAPI DllMain(HINSTANCE dll, DWORD why, void *unused) {
    self = dll;
    return TRUE;
}
