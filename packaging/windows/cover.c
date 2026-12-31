/* cover.dll: how the installer looks. NSIS does the work and says what stands where; this draws the window from a picture
   that backdrop.py puts together, with its own title bar, a choice of language, and the controls.

   Places are dots at 100 % from the top left of the window; they grow with the scale that the person has set in Windows.
   Words come in both languages with a mark in between, "ไทย¦English", so that the window can change its language at once. */
#include <windows.h>
#include <math.h>
#include <shlwapi.h>
#include <usp10.h>
#include <wchar.h>

enum { WIDE = 768, HIGH = 512, CORNER = 16, TITLE_HIGH = 56, PAGE_X = 352, PAGE_Y = 186, PAGE_HIGH = 246, LARGEST_DOTS = 240 };
enum { BUTTONS_AT = 437, BUTTON_WIDE = 135, BUTTON_HIGH = 45, BUTTONS_END = 750, BETWEEN = 13 };
enum { WHITE = 0xffffff, INK = 0x23272e, SOFT = 0x464a52, LINE = 0xd6d6d6, PALE = 0xfafafa, SHADE = 0xe4e4e4, TRACK = 0xeceae4, TICKED = 0xffaa28,
       ORANGE = 0xffa028, DEEP = 0xf06e0a, CREAM = 0xfdebcf, FOLDER_BACK = 0xffb92e, FOLDER_FRONT = 0xffcb45 };
enum { NEXT = 1, CANCEL = 2, BACK = 3, PAGE_AREA = 1018 };      /* the numbers that NSIS gives its controls */
enum { LANGUAGES = 3001, SMALLER, CLOSER, STOP };               /* and those of the controls made here */
enum { PLAIN, MAIN, CHECK, WORDS, FRAME, FOLDER, BAR, GLYPH, PICKER, PATH };  /* the kinds of controls that are drawn here */
enum { LEFT, MIDDLE, RIGHT };
enum { CTRL_A = 1 };

#define REGULAR L"Anuphan"
#define SEMIBOLD L"Anuphan SemiBold"
#define SPARE_THAI L"Leelawadee UI"
#define SPARE_ENGLISH L"Segoe UI"
#define BETWEEN_LANGUAGES L'\xa6'

/* ---- what NSIS hands to a plugin ---- */

typedef struct Text { struct Text *next; wchar_t text[1]; } Text;
typedef UINT_PTR (*Callback)(int);
typedef struct { void *flags; void *run; void *check_name; int (__stdcall *stay)(HMODULE, Callback); } Extra;
#define EXPORTED(name) __declspec(dllexport) void name(HWND parent, int size, wchar_t *variables, Text **stack, Extra *extra)

typedef struct { HDC dc; int wide, high; DWORD *dots; HGDIOBJ before; } Canvas;

static HINSTANCE self;
static HWND window, stop_button;
static Canvas backdrop;
static BOOL is_english, is_stopped;
static int dots = 96, filled, text_size;
static wchar_t *fonts[2], *title, *tagline;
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

static void give(Text **stack, const wchar_t *what) {
    Text *top = GlobalAlloc(GPTR, sizeof *top + text_size * sizeof(wchar_t));
    lstrcpynW(top->text, what, text_size);
    top->next = *stack;
    *stack = top;
}

static void give_number(Text **stack, INT_PTR what) {
    wchar_t text[20];
    wsprintfW(text, L"%d", (int)what);
    give(stack, text);
}

typedef struct { wchar_t text[1024]; } Half;

/* The half of the words that is in the language in use. NSIS works in a second thread, so nothing is shared here. */
static Half chosen(const wchar_t *words) {
    Half half = {0};
    const wchar_t *mark = wcschr(words, BETWEEN_LANGUAGES), *from = mark && is_english ? mark + 1 : words;
    lstrcpynW(half.text, from, mark && !is_english ? min(1024, mark - words + 1) : 1024);
    return half;
}

/* ---- shapes with smooth edges ---- */

static int scaled(int length) { return MulDiv(length, dots, 96); }
static COLORREF gdi(int color) { return RGB(color >> 16, color >> 8 & 255, color & 255); }

static Canvas new_canvas(int wide, int high) {
    BITMAPINFO info = {{sizeof info.bmiHeader, wide, -high, 1, 32}};
    Canvas canvas = {CreateCompatibleDC(NULL), wide, high};
    canvas.before = SelectObject(canvas.dc, CreateDIBSection(NULL, &info, DIB_RGB_COLORS, (void **)&canvas.dots, NULL, 0));
    return canvas;
}

static void drop(Canvas canvas) {
    HGDIOBJ picture = SelectObject(canvas.dc, canvas.before);
    DeleteDC(canvas.dc);
    DeleteObject(picture);
}

static int mixed(int from, int to, float share) {
    int color = 0;
    for (int shift = 0; shift < 24; shift += 8) {
        int a = from >> shift & 255, b = to >> shift & 255;
        color |= (int)(a + (b - a) * share + 0.5f) << shift;
    }
    return color;
}

typedef struct { float left, top, right, bottom; } Box;
typedef struct { int from, to; BOOL is_sideways; } Paint;  /* from the top down, or from left to right */

static Box whole(Canvas canvas) { return (Box){0, 0, canvas.wide, canvas.high}; }
static Box inside(Box box, float by) { return (Box){box.left + by, box.top + by, box.right - by, box.bottom - by}; }
static Box box_at(float left, float top, float wide, float high) {
    float scale = dots / 96.0f;
    return (Box){left * scale, top * scale, (left + wide) * scale, (top + high) * scale};
}
static Paint only(int color) { return (Paint){color, color}; }

/* How much of a dot lies in a shape whose edge is this far away. */
static float covered(float distance) { return max(0.0f, min(1.0f, 0.5f - distance)); }

static void color_dot(Canvas canvas, int x, int y, int color, float share) {
    DWORD *dot = canvas.dots + y * canvas.wide + x;
    if (share > 0) *dot = mixed(*dot, color, share);
}

/* How far a dot is from the edge of a box with round corners; less than nothing inside it. */
static float from_box(float x, float y, Box box, float round) {
    float across = fabsf(x - (box.left + box.right) / 2) - (box.right - box.left) / 2 + round;
    float down = fabsf(y - (box.top + box.bottom) / 2) - (box.bottom - box.top) / 2 + round;
    return hypotf(max(across, 0.0f), max(down, 0.0f)) + min(max(across, down), 0.0f) - round;
}

static void fill_round(Canvas canvas, Box box, float round, Paint paint) {
    GdiFlush();
    round = min(round, min(box.right - box.left, box.bottom - box.top) / 2);
    for (int n = 0; n < canvas.wide * canvas.high; n++) {
        int x = n % canvas.wide, y = n / canvas.wide;
        float at = paint.is_sideways ? (x - box.left) / (box.right - box.left) : (y - box.top) / (box.bottom - box.top);
        int color = mixed(paint.from, paint.to, max(0.0f, min(1.0f, at)));
        color_dot(canvas, x, y, color, covered(from_box(x + 0.5f, y + 0.5f, box, round)));
    }
}

/* A line with round ends; its places are dots at 100 %. */
static void draw_stroke(Canvas canvas, Box line, float thick, int color) {
    float scale = dots / 96.0f, x0 = line.left * scale, y0 = line.top * scale, wide = line.right * scale - x0, high = line.bottom * scale - y0;
    GdiFlush();
    for (int n = 0; n < canvas.wide * canvas.high; n++) {
        int x = n % canvas.wide, y = n / canvas.wide;
        float across = x + 0.5f - x0, down = y + 0.5f - y0;
        float along = max(0.0f, min(1.0f, (across * wide + down * high) / (wide * wide + high * high)));
        color_dot(canvas, x, y, color, covered(hypotf(across - along * wide, down - along * high) - thick * scale / 2));
    }
}

/* An oval outline around a middle; its places are dots at 100 %. */
static void draw_oval(Canvas canvas, float middle_x, float middle_y, float half_wide, float half_high, float thick, int color) {
    float scale = dots / 96.0f;
    GdiFlush();
    for (int n = 0; n < canvas.wide * canvas.high; n++) {
        int x = n % canvas.wide, y = n / canvas.wide;
        float across = (x + 0.5f) / scale - middle_x, down = (y + 0.5f) / scale - middle_y;
        float a = across / half_wide, b = down / half_high, reach = hypotf(a, b), steep = hypotf(a / half_wide, b / half_high);
        if (steep > 0) color_dot(canvas, x, y, color, covered((fabsf(reach * (reach - 1) / steep) - thick / 2) * scale));
    }
}

/* ---- the picture behind everything ---- */

/* Makes one line of dots shorter: every new dot is the average of those it covers. */
static void shorten(const DWORD *from, int many, int step, DWORD *to, int few, int to_step) {
    double share = (double)many / few;
    for (int n = 0; n < few; n++) {
        double start = n * share, end = min((n + 1) * share, many), red = 0, green = 0, blue = 0;
        for (int at = (int)start; at < end; at++) {
            double part = min(end, at + 1) - max(start, at);
            DWORD dot = from[at * step];
            red += part * (dot >> 16 & 255), green += part * (dot >> 8 & 255), blue += part * (dot & 255);
        }
        to[n * to_step] = (DWORD)(red / share + 0.5) << 16 | (DWORD)(green / share + 0.5) << 8 | (DWORD)(blue / share + 0.5);
    }
}

static Canvas smaller(Canvas large, int wide, int high) {
    Canvas low = new_canvas(large.wide, high), small = new_canvas(wide, high);
    GdiFlush();
    for (int x = 0; x < large.wide; x++) shorten(large.dots + x, large.high, large.wide, low.dots + x, high, low.wide);
    for (int y = 0; y < high; y++) shorten(low.dots + y * low.wide, low.wide, 1, small.dots + y * wide, wide, 1);
    drop(low);
    return small;
}

static Canvas read_backdrop(const wchar_t *path) {
    BITMAP facts;
    HBITMAP picture = LoadImageW(NULL, path, IMAGE_BITMAP, 0, 0, LR_LOADFROMFILE | LR_CREATEDIBSECTION);
    if (!picture) {  /* a plain window is better than none */
        Canvas plain = new_canvas(scaled(WIDE), scaled(HIGH));
        fill_round(plain, whole(plain), 0, only(PALE));
        return plain;
    }
    GetObjectW(picture, sizeof facts, &facts);
    Canvas large = new_canvas(facts.bmWidth, abs(facts.bmHeight));
    HDC dc = CreateCompatibleDC(NULL);
    HGDIOBJ before = SelectObject(dc, picture);
    BitBlt(large.dc, 0, 0, large.wide, large.high, dc, 0, 0, SRCCOPY);
    SelectObject(dc, before);
    DeleteDC(dc);
    DeleteObject(picture);
    Canvas fitting = smaller(large, scaled(WIDE), scaled(HIGH));
    drop(large);
    return fitting;
}

/* Copies what lies behind a window of ours. */
static void put_backdrop(HWND what, HDC dc, int wide, int high) {
    POINT at = {0, 0};
    MapWindowPoints(what, window, &at, 1);
    BitBlt(dc, 0, 0, wide, high, backdrop.dc, at.x, at.y, SRCCOPY);
}

/* ---- words ---- */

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

/* The size is ten times that at 100 %. */
static HFONT font(int size, BOOL is_bold) {
    const wchar_t *own = is_bold ? SEMIBOLD : REGULAR, *spare = is_english ? SPARE_ENGLISH : SPARE_THAI;
    BOOL has_own = has_font(own);
    return CreateFontW(-MulDiv(size, dots, 960), 0, 0, 0, is_bold && !has_own ? FW_SEMIBOLD : FW_NORMAL, 0, 0, 0, DEFAULT_CHARSET, 0, 0,
                       CLEARTYPE_QUALITY, 0, has_own ? own : spare);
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

typedef struct { int size, color, line; BOOL is_bold; int side; } Style;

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

static int start_of(RECT box, int wide, int side) {
    if (side == LEFT) return box.left;
    return side == MIDDLE ? (box.left + box.right - wide) / 2 : box.right - wide;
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
        write_line(dc, text, length, start_of(box, size.cx, style.side), y + (style.line - size.cy) / 2);
        if (!text[length]) break;
        text += length + 1;
    }
    SelectObject(dc, before);
    DeleteObject(own);
}

/* ---- the controls ---- */

typedef struct { WNDPROC before; int kind; Style style; wchar_t *words; BOOL is_under_mouse; } Dress;
#define DRESS L"cover"

static Dress *dress_of(HWND what) { return GetPropW(what, DRESS); }

static BOOL shows_focus(HWND what) {
    return GetFocus() == what && !(SendMessageW(what, WM_QUERYUISTATE, 0, 0) & UISF_HIDEFOCUS);
}

static void write_own_text(HWND what, Canvas canvas, RECT area) {
    Dress *dress = dress_of(what);
    wchar_t text[1024];
    GetWindowTextW(what, text, 1024);
    if (!dress->style.line) dress->style.line = area.bottom;
    write_text(canvas.dc, text, area, dress->style);
}

static void draw_button(HWND what, Canvas canvas, RECT area) {
    Dress *dress = dress_of(what);
    BOOL is_main = dress->kind == MAIN, is_down = SendMessageW(what, BM_GETSTATE, 0, 0) & BST_PUSHED, has_focus = shows_focus(what);
    Paint paint = is_main ? (Paint){ORANGE, DEEP} : (Paint){PALE, SHADE};
    float round = min(scaled(17), area.bottom / 2.0f), thick = max(1, scaled(1));
    Box box = whole(canvas);
    if (dress->is_under_mouse) paint.from = mixed(paint.from, paint.to, 0.5f);
    if (is_down) paint = only(paint.to);
    if (!is_main || has_focus) {
        fill_round(canvas, box, round, only(has_focus ? INK : LINE));
        thick = has_focus ? scaled(2) : thick;
        box = inside(box, thick), round -= thick;
    }
    if (is_main && has_focus) {
        fill_round(canvas, box, round, only(WHITE));
        box = inside(box, thick), round -= thick;
    }
    fill_round(canvas, box, round, paint);
    if (!IsWindowEnabled(what)) dress->style.color = LINE;
    write_own_text(what, canvas, area);
}

static void draw_check(HWND what, Canvas canvas, RECT area) {
    enum { SIDE = 21 };
    BOOL is_checked = SendMessageW(what, BM_GETCHECK, 0, 0) == BST_CHECKED, has_focus = shows_focus(what);
    float top = (area.bottom * 96.0f / dots - SIDE) / 2;
    Box box = box_at(0, top, SIDE, SIDE);
    fill_round(canvas, box, scaled(5), only(has_focus ? INK : is_checked ? TICKED : dress_of(what)->is_under_mouse ? SOFT : 0xb9b9b9));
    if (!is_checked || has_focus) box = inside(box, max(1, scaled(has_focus ? 2 : 1)));
    fill_round(canvas, box, scaled(4), only(is_checked ? TICKED : WHITE));
    if (is_checked) {
        draw_stroke(canvas, (Box){5.5f, top + 11, 9, top + 14.5f}, 2.6f, WHITE);
        draw_stroke(canvas, (Box){9, top + 14.5f, 15.5f, top + 7}, 2.6f, WHITE);
    }
    area.left = scaled(SIDE + 8);
    write_own_text(what, canvas, area);
}

static void draw_words(HWND what, Canvas canvas, RECT area) { write_own_text(what, canvas, area); }

/* The white box around the place to type in. */
static void draw_frame(HWND what, Canvas canvas, RECT area) {
    BOOL is_in_use = GetFocus() == GetWindow(what, GW_HWNDPREV);
    fill_round(canvas, whole(canvas), scaled(5), only(is_in_use ? ORANGE : LINE));
    fill_round(canvas, inside(whole(canvas), max(1, scaled(is_in_use ? 2 : 1))), scaled(4), only(WHITE));
}

/* While nobody types there, a path that is too long is cut in the middle. */
static void draw_path(HWND what, Canvas canvas, RECT area) {
    Style style = dress_of(what)->style;
    wchar_t text[1024];
    HFONT own = font(style.size, style.is_bold);
    HGDIOBJ before = SelectObject(canvas.dc, own);
    GetWindowTextW(what, text, 1024);
    if (lstrlenW(text) < MAX_PATH) PathCompactPathW(canvas.dc, text, area.right);
    SelectObject(canvas.dc, before);
    DeleteObject(own);
    fill_round(canvas, whole(canvas), 0, only(WHITE));
    style.line = area.bottom;
    write_text(canvas.dc, text, area, style);
}

static void draw_folder(HWND what, Canvas canvas, RECT area) {
    fill_round(canvas, box_at(1, 1, 12, 12), scaled(2), only(FOLDER_BACK));
    fill_round(canvas, box_at(1, 4, 27, 18), scaled(3), only(FOLDER_BACK));
    fill_round(canvas, box_at(1, 8, 27, 15), scaled(3), only(FOLDER_FRONT));
}

static void draw_bar(HWND what, Canvas canvas, RECT area) {
    Box box = whole(canvas), done = box;
    done.right = max(box.bottom, box.right * filled / 100);
    fill_round(canvas, box, box.bottom / 2, only(TRACK));
    if (filled) fill_round(canvas, done, box.bottom / 2, (Paint){0xf9941e, 0xf37b10, TRUE});
}

static void draw_glyph(HWND what, Canvas canvas, RECT area) {
    BOOL is_closer = GetDlgCtrlID(what) == CLOSER;
    if (dress_of(what)->is_under_mouse) fill_round(canvas, whole(canvas), scaled(8), only(SHADE));
    if (!is_closer) {
        draw_stroke(canvas, (Box){10, 16, 25, 16}, 1.7f, INK);
        return;
    }
    draw_stroke(canvas, (Box){11, 9.5f, 25, 23.5f}, 1.7f, INK);
    draw_stroke(canvas, (Box){25, 9.5f, 11, 23.5f}, 1.7f, INK);
}

static void draw_picker(HWND what, Canvas canvas, RECT area) {
    BOOL is_marked = shows_focus(what) || dress_of(what)->is_under_mouse;
    fill_round(canvas, whole(canvas), area.bottom, only(is_marked ? ORANGE : LINE));
    fill_round(canvas, inside(whole(canvas), max(1, scaled(1))), area.bottom, only(WHITE));
    draw_oval(canvas, 15, 12, 6, 6, 1, SOFT);
    draw_oval(canvas, 15, 12, 2.7f, 6, 1, SOFT);
    draw_stroke(canvas, (Box){9.5f, 12, 20.5f, 12}, 1, SOFT);
    for (float down = 0; down < 4; down += 0.5f) draw_stroke(canvas, (Box){79 + down * 0.8f, 10.5f + down, 85 - down * 0.8f, 10.5f + down}, 0.8f, SOFT);
    area.left = scaled(27);
    write_own_text(what, canvas, area);
}

static void (*const drawers[])(HWND, Canvas, RECT) = {
    [PLAIN] = draw_button, [MAIN] = draw_button, [CHECK] = draw_check, [WORDS] = draw_words, [FRAME] = draw_frame,
    [FOLDER] = draw_folder, [BAR] = draw_bar, [GLYPH] = draw_glyph, [PICKER] = draw_picker, [PATH] = draw_path};

/* Draws in memory first, so that nothing flickers. */
static void paint_control(HWND what) {
    PAINTSTRUCT info;
    RECT area;
    HDC screen = BeginPaint(what, &info);
    GetClientRect(what, &area);
    Canvas canvas = new_canvas(max(1, area.right), max(1, area.bottom));
    put_backdrop(what, canvas.dc, area.right, area.bottom);
    drawers[dress_of(what)->kind](what, canvas, area);
    BitBlt(screen, 0, 0, area.right, area.bottom, canvas.dc, 0, 0, SRCCOPY);
    drop(canvas);
    EndPaint(what, &info);
}

/* Gives a control its words, in both languages. */
static void say(HWND what, wchar_t *words) {
    Dress *dress = dress_of(what);
    if (dress) dress->words = words;
    SetWindowTextW(what, chosen(words).text);
}

static void say_that_it_failed(void);

static LRESULT CALLBACK control_events(HWND what, UINT event, WPARAM w, LPARAM l) {
    Dress *dress = dress_of(what);
    WNDPROC before = dress->before;
    BOOL is_typed_in = dress->kind == PATH && GetFocus() == what;  /* Windows then draws it, with the caret */
    if (event == WM_ERASEBKGND && !is_typed_in) return 1;
    if (event == WM_PAINT && !is_typed_in) {
        paint_control(what);
        return 0;
    }
    if (event == WM_MOUSEMOVE && !dress->is_under_mouse) {
        TRACKMOUSEEVENT leave = {sizeof leave, TME_LEAVE, what, 0};
        dress->is_under_mouse = TrackMouseEvent(&leave);
        InvalidateRect(what, NULL, FALSE);
    }
    if (event == WM_MOUSELEAVE) dress->is_under_mouse = FALSE;
    if (event == WM_CHAR && w == CTRL_A && dress->kind == PATH) return SendMessageW(what, EM_SETSEL, 0, -1);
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

static Style style_of(int kind) {
    switch (kind) {
        case MAIN: return (Style){175, WHITE, 0, TRUE, MIDDLE};
        case PLAIN: return (Style){175, INK, 0, TRUE, MIDDLE};
        case PATH: case PICKER: return (Style){130, INK};
        default: return (Style){150, INK};
    }
}

static void dress_up(HWND what, int kind, Style style) {
    Dress *dress = HeapAlloc(GetProcessHeap(), HEAP_ZERO_MEMORY, sizeof *dress);
    dress->kind = kind, dress->style = style;
    dress->before = (WNDPROC)GetWindowLongPtrW(what, GWLP_WNDPROC);
    SetPropW(what, DRESS, dress);
    SetWindowLongPtrW(what, GWLP_WNDPROC, (LONG_PTR)control_events);
}

static HWND new_control(HWND parent, const wchar_t *class, int kind, int id, DWORD look, RECT place, wchar_t *words) {
    HWND control = CreateWindowExW(0, class, NULL, WS_CHILD | WS_VISIBLE | WS_CLIPSIBLINGS | look, place.left, place.top, place.right - place.left,
                                   place.bottom - place.top, parent, (HMENU)(INT_PTR)id, self, NULL);
    dress_up(control, kind, style_of(kind));
    say(control, words);
    return control;
}

static RECT place_of(int x, int y, int wide, int high) {
    return (RECT){scaled(x), scaled(y), scaled(x + wide), scaled(y + high)};
}

static RECT place_on_page(int x, int y, int wide, int high) {
    RECT place = place_of(x, y, wide, high);
    OffsetRect(&place, -scaled(PAGE_X), -scaled(PAGE_Y));
    return place;
}

/* ---- the buttons at the bottom ---- */

/* Puts a button so that it ends at right. Returns where the next one ends. A button without words is not shown. */
static int place_button(HWND button, int right) {
    Dress *dress = dress_of(button);
    Half words = chosen(dress->words);
    const wchar_t *text = words.text;
    int wide = max(scaled(BUTTON_WIDE), width_of(text, dress->style) + scaled(44));
    if (!*text) {
        ShowWindow(button, SW_HIDE);
        return right;
    }
    SetWindowPos(button, HWND_TOP, right - wide, scaled(BUTTONS_AT), wide, scaled(BUTTON_HIGH), SWP_SHOWWINDOW | SWP_NOACTIVATE);
    return right - wide - scaled(BETWEEN);
}

static void place_buttons(void) {
    place_button(GetDlgItem(window, CANCEL), place_button(GetDlgItem(window, NEXT), scaled(BUTTONS_END)));
}

static void set_buttons(wchar_t *main_button, wchar_t *other_button) {
    HWND next = GetDlgItem(window, NEXT), cancel = GetDlgItem(window, CANCEL);
    BOOL is_working = !*main_button && !*other_button;
    say(next, main_button), say(cancel, other_button);
    place_buttons();
    if (!is_working) EnableWindow(next, TRUE), EnableWindow(cancel, TRUE);
    ShowWindow(GetDlgItem(window, LANGUAGES), *main_button && *other_button ? SW_SHOW : SW_HIDE);
    EnableMenuItem(GetSystemMenu(window, FALSE), SC_CLOSE, is_working ? MF_GRAYED : MF_ENABLED);  /* NSIS leaves it grey after its work */
}

static void remove_stop_button(void) {
    if (stop_button) DestroyWindow(stop_button);
    stop_button = NULL;
}

static void say_that_it_failed(void) {
    HWND heading = on_failure.heading;
    on_failure.heading = NULL;
    remove_stop_button();
    say(heading, on_failure.sorry);
    say(on_failure.step, on_failure.advice);
    set_buttons(L"", on_failure.close);
}

/* ---- the language ---- */

static BOOL CALLBACK say_again(HWND what, LPARAM unused) {
    Dress *dress = dress_of(what);
    wchar_t class[20];
    GetClassNameW(what, class, 20);
    if (lstrcmpW(class, L"#32770") && dress && dress->words) SetWindowTextW(what, chosen(dress->words).text);
    return TRUE;
}

static void use_language(BOOL english) {
    is_english = english;
    EnumChildWindows(window, say_again, 0);
    if (*dress_of(GetDlgItem(window, CANCEL))->words) place_buttons();
    InvalidateRect(window, NULL, FALSE);
}

static const wchar_t *const language_names[] = {L"ไทย", L"English"};

static void choose_language(void) {
    RECT place;
    HMENU menu = CreatePopupMenu();
    GetWindowRect(GetDlgItem(window, LANGUAGES), &place);
    for (int n = 0; n < 2; n++) AppendMenuW(menu, MF_OWNERDRAW, n + 1, language_names[n]);
    int picked = TrackPopupMenu(menu, TPM_RETURNCMD, place.left, place.bottom + scaled(3), 0, window, NULL);
    DestroyMenu(menu);
    if (picked) use_language(picked == 2);
}

static void measure_language(MEASUREITEMSTRUCT *item) { item->itemWidth = scaled(80), item->itemHeight = scaled(28); }

static void draw_language(const DRAWITEMSTRUCT *item) {
    RECT place = item->rcItem;
    Canvas canvas = new_canvas(place.right - place.left, place.bottom - place.top);
    RECT area = {scaled(11), 0, canvas.wide, canvas.high};
    int english = item->itemID == 2;
    fill_round(canvas, whole(canvas), 0, only(WHITE));
    if (item->itemState & ODS_SELECTED) fill_round(canvas, inside(whole(canvas), scaled(2)), scaled(5), only(CREAM));
    write_text(canvas.dc, language_names[english], area, (Style){130, INK, canvas.high, english == is_english});
    if (english == is_english) {
        float right = canvas.wide * 96.0f / dots;
        draw_stroke(canvas, (Box){right - 19, 14.5f, right - 16.5f, 17}, 1.4f, DEEP);
        draw_stroke(canvas, (Box){right - 16.5f, 17, right - 11.5f, 11}, 1.4f, DEEP);
    }
    BitBlt(item->hDC, place.left, place.top, canvas.wide, canvas.high, canvas.dc, 0, 0, SRCCOPY);
    drop(canvas);
}

/* ---- the window and its pages ---- */

static void paint_window(HWND what) {
    PAINTSTRUCT info;
    HDC screen = BeginPaint(what, &info);
    Canvas canvas = new_canvas(backdrop.wide, backdrop.high);
    BitBlt(canvas.dc, 0, 0, canvas.wide, canvas.high, backdrop.dc, 0, 0, SRCCOPY);
    write_text(canvas.dc, chosen(title).text, place_of(59, 18, 400, 24), (Style){135, INK, scaled(24)});
    write_text(canvas.dc, chosen(tagline).text, place_of(478, 121, 270, 24), (Style){155, SOFT, scaled(24)});
    BitBlt(screen, 0, 0, canvas.wide, canvas.high, canvas.dc, 0, 0, SRCCOPY);
    drop(canvas);
    EndPaint(what, &info);
}

static void close_window(void) {
    if (stop_button) SendMessageW(stop_button, BM_CLICK, 0, 0);
    else PostMessageW(window, WM_CLOSE, 0, 0);
}

static BOOL did_command(int id) {
    switch (id) {
        case LANGUAGES: choose_language(); return TRUE;
        case SMALLER: ShowWindow(window, SW_MINIMIZE); return TRUE;
        case CLOSER: close_window(); return TRUE;
        case STOP: is_stopped = TRUE; EnableWindow(stop_button, FALSE); return TRUE;
        default: return FALSE;
    }
}

static LRESULT CALLBACK window_events(HWND what, UINT event, WPARAM w, LPARAM l) {
    WNDPROC before = GetPropW(what, DRESS);
    POINT at = {(short)LOWORD(l), (short)HIWORD(l)};
    switch (event) {
        case WM_ERASEBKGND: return 1;
        case WM_PAINT: paint_window(what); return 0;
        case WM_NCHITTEST: ScreenToClient(what, &at); return at.y < scaled(TITLE_HIGH) ? HTCAPTION : HTCLIENT;
        case WM_COMMAND: if (did_command(LOWORD(w))) return 0; break;
        case WM_MEASUREITEM: measure_language((MEASUREITEMSTRUCT *)l); return TRUE;
        case WM_DRAWITEM: draw_language((const DRAWITEMSTRUCT *)l); return TRUE;
        case WM_NCDESTROY: RemovePropW(what, DRESS);
    }
    return CallWindowProcW(before, what, event, w, l);
}

static LRESULT CALLBACK page_events(HWND what, UINT event, WPARAM w, LPARAM l) {
    WNDPROC before = GetPropW(what, DRESS);
    RECT area;
    switch (event) {
        case WM_ERASEBKGND:
            GetClientRect(what, &area);
            put_backdrop(what, (HDC)w, area.right, area.bottom);
            return 1;
        case WM_CTLCOLOREDIT:
            SetTextColor((HDC)w, gdi(INK));
            SetBkColor((HDC)w, gdi(WHITE));
            return (LRESULT)GetStockObject(WHITE_BRUSH);
        case WM_COMMAND:
            if (HIWORD(w) == EN_SETFOCUS || HIWORD(w) == EN_KILLFOCUS) InvalidateRect(GetWindow((HWND)l, GW_HWNDNEXT), NULL, FALSE);
            break;
        case WM_NCDESTROY: RemovePropW(what, DRESS);
    }
    return CallWindowProcW(before, what, event, w, l);
}

static void take_over(HWND what, WNDPROC events) {
    SetPropW(what, DRESS, (HANDLE)GetWindowLongPtrW(what, GWLP_WNDPROC));
    SetWindowLongPtrW(what, GWLP_WNDPROC, (LONG_PTR)events);
}

/* The largest scale, up to the one set in Windows, at which the window leaves the taskbar free. */
static int fitting_dots(int wanted, RECT desk) {
    int fitting = min((desk.right - desk.left) * 96 / WIDE, (desk.bottom - desk.top) * 96 / HIGH);
    return min(min(wanted, LARGEST_DOTS), fitting);
}

/* Windows 11 rounds the corners smoothly by itself; before that they are cut. */
static void round_corners(void) {
    typedef HRESULT (WINAPI *Setter)(HWND, DWORD, const void *, DWORD);
    enum { CORNERS = 33, ROUND = 2 };
    HMODULE library = LoadLibraryExW(L"dwmapi.dll", NULL, LOAD_LIBRARY_SEARCH_SYSTEM32);
    Setter set = library ? (Setter)(void *)GetProcAddress(library, "DwmSetWindowAttribute") : NULL;
    int wanted = ROUND, corner = scaled(2 * CORNER);
    if (set && SUCCEEDED(set(window, CORNERS, &wanted, sizeof wanted))) return;
    SetWindowRgn(window, CreateRoundRectRgn(0, 0, scaled(WIDE) + 1, scaled(HIGH) + 1, corner, corner), FALSE);
}

static void remove_frame(RECT desk) {
    LONG look = GetWindowLongW(window, GWL_STYLE) & ~(WS_CAPTION | WS_THICKFRAME), more = GetWindowLongW(window, GWL_EXSTYLE);
    int wide = scaled(WIDE), high = scaled(HIGH);
    SetWindowLongW(window, GWL_STYLE, look | WS_POPUP | WS_SYSMENU | WS_MINIMIZEBOX | WS_CLIPCHILDREN);
    SetWindowLongW(window, GWL_EXSTYLE, more & ~(WS_EX_DLGMODALFRAME | WS_EX_WINDOWEDGE | WS_EX_CLIENTEDGE | WS_EX_STATICEDGE));
    SetClassLongW(window, GCL_STYLE, GetClassLongW(window, GCL_STYLE) | CS_DROPSHADOW);
    SetWindowPos(window, NULL, (desk.left + desk.right - wide) / 2, (desk.top + desk.bottom - high) / 2, wide, high, SWP_NOZORDER | SWP_FRAMECHANGED);
    round_corners();
}

/* Handed to NSIS, which then keeps this library loaded between the calls. */
static UINT_PTR stay(int what) { return 0; }

/* open PICTURE FONT BOLD_FONT LANGUAGE TITLE LINE_UNDER_THE_NAME. Call it in .onGUIInit. */
EXPORTED(open) {
    HDC screen = GetDC(NULL);
    RECT desk;
    text_size = size;
    window = parent;
    extra->stay(self, stay);
    SystemParametersInfoW(SPI_GETWORKAREA, 0, &desk, 0);
    dots = fitting_dots(GetDeviceCaps(screen, LOGPIXELSX), desk);
    ReleaseDC(NULL, screen);
    backdrop = read_backdrop(taken(stack));
    for (int n = 0; n < 2; n++) AddFontResourceExW(fonts[n] = taken(stack), FR_PRIVATE, NULL);
    is_english = !lstrcmpW(taken(stack), L"en");
    title = taken(stack), tagline = taken(stack);

    for (HWND child = GetWindow(parent, GW_CHILD); child; child = GetWindow(child, GW_HWNDNEXT)) ShowWindow(child, SW_HIDE);
    take_over(parent, window_events);
    remove_frame(desk);
    SetWindowPos(GetDlgItem(parent, PAGE_AREA), NULL, scaled(PAGE_X), scaled(PAGE_Y), scaled(WIDE) - scaled(PAGE_X), scaled(PAGE_HIGH), SWP_NOZORDER);
    SetWindowPos(GetDlgItem(parent, BACK), NULL, -5000, 0, 0, 0, SWP_NOZORDER);
    dress_up(GetDlgItem(parent, NEXT), MAIN, style_of(MAIN));
    dress_up(GetDlgItem(parent, CANCEL), PLAIN, style_of(PLAIN));
    new_control(parent, L"BUTTON", PICKER, LANGUAGES, WS_TABSTOP, place_of(555, 18, 95, 24), L"ไทย\xa6" L"English");
    new_control(parent, L"BUTTON", GLYPH, SMALLER, 0, place_of(667, 13, 35, 33), L"ย่อหน้าต่าง\xa6Minimize");
    new_control(parent, L"BUTTON", GLYPH, CLOSER, 0, place_of(717, 13, 36, 33), L"ปิด\xa6" L"Close");
}

/* close: lets go of the font files, so that Windows can delete them. Call it in .onGUIEnd. */
EXPORTED(close) {
    ShowWindow(window, SW_HIDE);  /* clearing up takes a moment */
    for (int n = 0; n < 2; n++) RemoveFontResourceExW(fonts[n], FR_PRIVATE, NULL);
}

/* language: returns th or en. */
EXPORTED(language) { give(stack, is_english ? L"en" : L"th"); }

/* pick LANGUAGE WORDS: returns the half of the words in that language, or in the one that the window shows. */
EXPORTED(pick) {
    text_size = size;
    const wchar_t *language = taken(stack);
    if (!window) is_english = !lstrcmpW(language, L"en");
    give(stack, chosen(taken(stack)).text);
}

/* page WINDOW MAIN_BUTTON OTHER_BUTTON: empties the window of a page. A button without words is not shown. */
EXPORTED(page) {
    HWND page = handle(stack);
    for (HWND child = GetWindow(page, GW_CHILD); child; child = GetWindow(child, GW_HWNDNEXT)) ShowWindow(child, SW_HIDE);
    if (!GetPropW(page, DRESS)) take_over(page, page_events);
    SetWindowLongW(page, GWL_STYLE, GetWindowLongW(page, GWL_STYLE) | WS_CLIPCHILDREN);
    remove_stop_button();
    wchar_t *main_button = taken(stack);
    set_buttons(main_button, taken(stack));
}

/* text PAGE X Y WIDTH LINES LINE_HEIGHT SIZE IS_BOLD COLOR SIDE WORDS: returns the control. The size is ten times that at 100 %. */
EXPORTED(text) {
    HWND page = handle(stack);
    int x = number(stack), y = number(stack), wide = number(stack), lines = number(stack), high = number(stack);
    Style style = {.size = number(stack), .line = scaled(high)};
    style.is_bold = number(stack), style.color = number(stack), style.side = number(stack);
    RECT place = place_on_page(x, y, wide, 0);
    place.bottom = place.top + lines * style.line;
    HWND control = new_control(page, L"STATIC", WORDS, 0, SS_NOPREFIX, place, taken(stack));
    dress_of(control)->style = style;
    InvalidateRect(control, NULL, FALSE);
    give_number(stack, (INT_PTR)control);
}

/* change CONTROL WORDS: changes a text. */
EXPORTED(change) {
    HWND control = handle(stack);
    say(control, taken(stack));
}

/* field PAGE X Y WIDTH HEIGHT TEXT: a white box to type in. Returns the control that holds the text. */
EXPORTED(field) {
    enum { LINE_HIGH = 21, MARGIN = 11 };
    HWND page = handle(stack);
    int x = number(stack), y = number(stack), wide = number(stack), high = number(stack);
    RECT box = place_on_page(x, y, wide, high), line = place_on_page(x + MARGIN, y + (high - LINE_HIGH) / 2, wide - 2 * MARGIN, LINE_HIGH);
    HWND edit = CreateWindowExW(0, L"EDIT", taken(stack), WS_CHILD | WS_VISIBLE | WS_TABSTOP | WS_CLIPSIBLINGS | ES_AUTOHSCROLL, line.left, line.top,
                                line.right - line.left, line.bottom - line.top, page, NULL, self, NULL);
    SendMessageW(edit, WM_SETFONT, (WPARAM)font(130, FALSE), FALSE);
    SendMessageW(edit, EM_SETMARGINS, EC_LEFTMARGIN | EC_RIGHTMARGIN, 0);
    dress_up(edit, PATH, style_of(PATH));
    HWND frame = new_control(page, L"STATIC", FRAME, 0, 0, box, L"");
    SetWindowPos(frame, edit, 0, 0, 0, 0, SWP_NOMOVE | SWP_NOSIZE | SWP_NOACTIVATE);
    give_number(stack, (INT_PTR)edit);
}

/* folder PAGE X Y: the small picture of a folder. */
EXPORTED(folder) {
    HWND page = handle(stack);
    int x = number(stack), y = number(stack);
    new_control(page, L"STATIC", FOLDER, 0, 0, place_on_page(x, y, 30, 26), L"");
}

/* bar PAGE X Y WIDTH HEIGHT: shows how far the work is. Returns the control. */
EXPORTED(bar) {
    HWND page = handle(stack);
    int x = number(stack), y = number(stack), wide = number(stack), high = number(stack);
    give_number(stack, (INT_PTR)new_control(page, L"STATIC", BAR, 0, 0, place_on_page(x, y, wide, high), L""));
}

/* dress CONTROL KIND X Y WIDTH HEIGHT WORDS: a control that nsDialogs has made. */
EXPORTED(dress) {
    HWND control = handle(stack);
    int kind = number(stack), x = number(stack), y = number(stack), wide = number(stack), high = number(stack);
    RECT place = place_on_page(x, y, wide, high);
    SetWindowPos(control, NULL, place.left, place.top, place.right - place.left, place.bottom - place.top, SWP_NOZORDER);
    dress_up(control, kind, style_of(kind));
    if (kind == PLAIN) dress_of(control)->style.size = 155;  /* a small button inside a page */
    say(control, taken(stack));
}

/* fill BAR PERCENT */
EXPORTED(fill) {
    HWND bar = handle(stack);
    filled = number(stack);
    InvalidateRect(bar, NULL, FALSE);
    UpdateWindow(bar);
}

/* stoppable WORDS: a button to stop the work with. */
EXPORTED(stoppable) {
    is_stopped = FALSE;
    stop_button = new_control(window, L"BUTTON", PLAIN, STOP, WS_TABSTOP, place_of(BUTTONS_END - BUTTON_WIDE, BUTTONS_AT, BUTTON_WIDE, BUTTON_HIGH), taken(stack));
}

/* stopped: returns 1 when that button has been pressed. */
EXPORTED(stopped) { give_number(stack, is_stopped); }

/* failing HEADING STEP WORDS WORDS BUTTON: what these two controls and the button say when NSIS has to give up. */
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
