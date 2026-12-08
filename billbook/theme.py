"""BillBook's three original themes and the ttk styling that applies them."""

from tkinter import ttk

FONT = "Segoe UI"
MONO = "Consolas"

THEMES = {
    "teal": {
        "name": "Teal Ledger",
        "bg": "#F7F8F6", "surface": "#FFFFFF", "border": "#D5DBD8", "text": "#1B2422",
        "muted": "#56625F", "accent": "#0F5E5A", "accent_hover": "#0A4441", "accent_fg": "#FFFFFF",
        "accent_soft": "#E6F0EE", "due": "#8A5A12", "paid": "#0F5E5A", "field": "#FFFFFF",
        "select": "#CFE3DF", "heading": "#EEF1EF", "receipt": "#FFFFFF",
        "rail": "#12302E", "rail_fg": "#DCE9E6", "rail_title": "#FFFFFF", "rail_active": "#1E4A46",
        "rail_active_fg": "#FFFFFF", "rail_dot": "#E0A43A", "rail_muted": "#A9C4BF",
        "bar": "#12302E", "bar_fg": "#F7F8F6", "danger": "#B42318",
    },
    "indigo": {
        "name": "Indigo Night",
        "bg": "#14161F", "surface": "#1D2030", "border": "#2C3149", "text": "#E8EAF4",
        "muted": "#A3A9C2", "accent": "#8EA0FF", "accent_hover": "#B4C0FF", "accent_fg": "#0E1018",
        "accent_soft": "#232739", "due": "#F2B661", "paid": "#8EA0FF", "field": "#14161F",
        "select": "#2E3552", "heading": "#232739", "receipt": "#262A3D",
        "rail": "#0E1018", "rail_fg": "#C9CDE0", "rail_title": "#FFFFFF", "rail_active": "#232739",
        "rail_active_fg": "#FFFFFF", "rail_dot": "#F2B661", "rail_muted": "#A3A9C2",
        "bar": "#262A3D", "bar_fg": "#E8EAF4", "danger": "#FF9DA7",
    },
    "rosewood": {
        "name": "Rosewood",
        "bg": "#FBF7F5", "surface": "#FFFFFF", "border": "#E8DCD8", "text": "#2A1E22",
        "muted": "#6B5A5F", "accent": "#8C2F4B", "accent_hover": "#6B2138", "accent_fg": "#FFFFFF",
        "accent_soft": "#F3D9E0", "due": "#8C2F4B", "paid": "#2F6B4F", "field": "#FFFFFF",
        "select": "#FBEFF2", "heading": "#F7EEEB", "receipt": "#FFFFFF",
        "rail": "#F3E9E6", "rail_fg": "#2A1E22", "rail_title": "#8C2F4B", "rail_active": "#FFFFFF",
        "rail_active_fg": "#8C2F4B", "rail_dot": "#8C2F4B", "rail_muted": "#6B5A5F",
        "bar": "#2A1E22", "bar_fg": "#FBF7F5", "danger": "#F3B6C6",
    },
}

DEFAULT_THEME = "teal"


def get_theme(key):
    return THEMES.get(key) or THEMES[DEFAULT_THEME]


def apply_style(root, t):
    s = ttk.Style(root)
    s.theme_use("clam")
    base = (FONT, 10)
    s.configure(".", background=t["bg"], foreground=t["text"], fieldbackground=t["field"],
                bordercolor=t["border"], lightcolor=t["border"], darkcolor=t["border"],
                troughcolor=t["bg"], selectbackground=t["select"], selectforeground=t["text"],
                insertcolor=t["text"], font=base, focuscolor=t["accent"])

    for prefix, bg in (("", t["bg"]), ("Card.", t["surface"])):
        s.configure(f"{prefix}TFrame", background=bg)
        s.configure(f"{prefix}TLabel", background=bg, foreground=t["text"])
        s.configure(f"{prefix}TCheckbutton", background=bg, foreground=t["text"])
        s.map(f"{prefix}TCheckbutton", background=[("active", bg)],
              indicatorcolor=[("selected", t["accent"]), ("!selected", t["field"])])
        s.configure(f"{prefix}TRadiobutton", background=bg, foreground=t["text"])
        s.map(f"{prefix}TRadiobutton", background=[("active", bg)],
              indicatorcolor=[("selected", t["accent"]), ("!selected", t["field"])])
    s.configure("Muted.TLabel", background=t["bg"], foreground=t["muted"])
    s.configure("CardMuted.TLabel", background=t["surface"], foreground=t["muted"], font=(FONT, 9))
    s.configure("H1.TLabel", background=t["bg"], foreground=t["text"], font=(FONT, 20, "bold"))
    s.configure("H2.TLabel", background=t["surface"], foreground=t["text"], font=(FONT, 12, "bold"))
    s.configure("Number.TLabel", background=t["bg"], foreground=t["accent"], font=(MONO, 13, "bold"))

    s.configure("TEntry", fieldbackground=t["field"], foreground=t["text"], padding=(8, 4),
                bordercolor=t["border"], lightcolor=t["field"], darkcolor=t["field"])
    s.map("TEntry", bordercolor=[("focus", t["accent"])], lightcolor=[("focus", t["accent"])])
    s.configure("TCombobox", fieldbackground=t["field"], foreground=t["text"], padding=(8, 4),
                background=t["surface"], arrowcolor=t["muted"], bordercolor=t["border"],
                lightcolor=t["field"], darkcolor=t["field"])
    s.map("TCombobox", fieldbackground=[("readonly", t["field"])],
          foreground=[("readonly", t["text"])], bordercolor=[("focus", t["accent"])],
          selectbackground=[("readonly", t["field"])], selectforeground=[("readonly", t["text"])])
    root.option_add("*TCombobox*Listbox.background", t["field"])
    root.option_add("*TCombobox*Listbox.foreground", t["text"])
    root.option_add("*TCombobox*Listbox.selectBackground", t["select"])
    root.option_add("*TCombobox*Listbox.selectForeground", t["text"])
    root.option_add("*TCombobox*Listbox.font", base)

    s.configure("TButton", background=t["surface"], foreground=t["text"], padding=(14, 7),
                bordercolor=t["border"], lightcolor=t["surface"], darkcolor=t["surface"])
    s.map("TButton", background=[("active", t["accent_soft"]), ("pressed", t["accent_soft"])],
          bordercolor=[("focus", t["accent"])])
    s.configure("Accent.TButton", background=t["accent"], foreground=t["accent_fg"],
                bordercolor=t["accent"], lightcolor=t["accent"], darkcolor=t["accent"],
                font=(FONT, 10, "bold"))
    s.map("Accent.TButton", background=[("active", t["accent_hover"]), ("pressed", t["accent_hover"])],
          foreground=[("active", t["accent_fg"])])
    s.configure("Seg.Toolbutton", background=t["surface"], foreground=t["text"], padding=(12, 6),
                bordercolor=t["border"], lightcolor=t["surface"], darkcolor=t["surface"])
    s.map("Seg.Toolbutton", background=[("selected", t["accent"]), ("active", t["accent_soft"])],
          foreground=[("selected", t["accent_fg"])])

    s.configure("Treeview", background=t["surface"], fieldbackground=t["surface"],
                foreground=t["text"], rowheight=30, bordercolor=t["border"], borderwidth=0)
    s.map("Treeview", background=[("selected", t["select"])], foreground=[("selected", t["text"])])
    s.configure("Treeview.Heading", background=t["heading"], foreground=t["muted"],
                font=(FONT, 9, "bold"), relief="flat", padding=(6, 6), bordercolor=t["border"])
    s.map("Treeview.Heading", background=[("active", t["accent_soft"])])
    s.configure("Vertical.TScrollbar", background=t["surface"], troughcolor=t["surface"],
                bordercolor=t["surface"], arrowcolor=t["muted"], lightcolor=t["surface"],
                darkcolor=t["surface"])
    root.configure(bg=t["bg"])


def text_widget_colors(t):
    """Colours for plain tk.Text widgets so they match the ttk entries."""
    return dict(bg=t["field"], fg=t["text"], insertbackground=t["text"], relief="flat",
                highlightthickness=1, highlightbackground=t["border"], highlightcolor=t["accent"],
                selectbackground=t["select"], selectforeground=t["text"], font=(FONT, 10),
                padx=8, pady=6, wrap="word")
