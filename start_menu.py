import os
import sys
import json
import time
import threading
import subprocess
import tkinter as tk
from tkinter import messagebox, filedialog
from tkinter import ttk

# Global Styling Configuration
FONT_FAMILY = "Segoe UI"
COLOR_BG_START = "#1f1f1f"        # Acrylic Dark Background
COLOR_BG_CARD = "#2d2d2d"         # Hover state / input background
COLOR_TEXT_PRIMARY = "#ffffff"    # Primary White
COLOR_TEXT_MUTED = "#a1a1aa"      # Muted secondary text
COLOR_ACCENT = "#0078d4"          # Windows Accent Blue
COLOR_BORDER = "#333333"          # Subtle dark borders

class ScrollableFrame(tk.Frame):
    """A pure Tkinter scrollable container frame using Canvas and Scrollbar."""
    def __init__(self, container, *args, **kwargs):
        super().__init__(container, *args, **kwargs)
        self.canvas = tk.Canvas(self, bg=kwargs.get("bg", COLOR_BG_START), highlightthickness=0)
        self.scrollbar = ttk.Scrollbar(self, orient="vertical", command=self.canvas.yview)
        self.scrollable_frame = tk.Frame(self.canvas, bg=kwargs.get("bg", COLOR_BG_START))

        self.scrollable_frame.bind(
            "<Configure>",
            lambda e: self.canvas.configure(
                scrollregion=self.canvas.bbox("all")
            )
        )

        self.canvas_window = self.canvas.create_window((0, 0), window=self.scrollable_frame, anchor="nw")
        
        # Link canvas resizing to inner frame width
        self.canvas.bind("<Configure>", self._on_canvas_configure)
        self.canvas.configure(yscrollcommand=self.scrollbar.set)

        self.canvas.pack(side="left", fill="both", expand=True)
        self.scrollbar.pack(side="right", fill="y")
        
        # Mousewheel scroll hooks on hover
        self.canvas.bind("<Enter>", self._bind_mousewheel)
        self.canvas.bind("<Leave>", self._unbind_mousewheel)

    def _on_canvas_configure(self, event):
        self.canvas.itemconfigure(self.canvas_window, width=event.width)

    def _bind_mousewheel(self, event):
        self.canvas.bind_all("<MouseWheel>", self._on_mousewheel)

    def _unbind_mousewheel(self, event):
        self.canvas.unbind_all("<MouseWheel>")

    def _on_mousewheel(self, event):
        self.canvas.yview_scroll(int(-1 * (event.delta / 120)), "units")

class AppScanner:
    """Manages preloaded Windows system applications and scans for shortcuts."""
    def __init__(self, cache_dir):
        self.cache_dir = os.path.abspath(cache_dir)
        self.apps_json_path = os.path.join(self.cache_dir, "apps_list_v2.json")
        self.apps_list = []
        
        # Predefined system apps for immediate testing (with fallbacks)
        self.preloaded_apps = [
            {"name": "Notepad", "path": os.path.expandvars(r"%SystemRoot%\System32\notepad.exe"), "icon": "", "emoji": "📝"},
            {"name": "Calculator", "path": os.path.expandvars(r"%SystemRoot%\System32\calc.exe"), "icon": "", "emoji": "🧮"},
            {"name": "Paint", "path": os.path.expandvars(r"%SystemRoot%\System32\mspaint.exe"), "icon": "", "emoji": "🎨"},
            {"name": "Command Prompt", "path": os.path.expandvars(r"%SystemRoot%\System32\cmd.exe"), "icon": "", "emoji": "💻"},
            {"name": "File Explorer", "path": os.path.expandvars(r"%SystemRoot%\explorer.exe"), "icon": "", "emoji": "📁"},
            {"name": "Task Manager", "path": os.path.expandvars(r"%SystemRoot%\System32\taskmgr.exe"), "icon": "", "emoji": "⚙️"},
        ]
        
        if not os.path.exists(self.cache_dir):
            os.makedirs(self.cache_dir)
            
        self.load_cache_or_defaults()

    def load_cache_or_defaults(self):
        """Loads cached app list if available, otherwise initializes with preloaded defaults."""
        if os.path.exists(self.apps_json_path):
            try:
                with open(self.apps_json_path, "r", encoding="utf-8") as f:
                    self.apps_list = json.load(f)
                    # Verify preloaded apps are in the list
                    existing_names = [app["name"] for app in self.apps_list]
                    for papp in self.preloaded_apps:
                        if papp["name"] not in existing_names:
                            self.apps_list.insert(0, papp)
                return
            except Exception:
                pass
                
        # Initialize list with preloaded apps
        self.apps_list = list(self.preloaded_apps)

    def save_cache(self):
        try:
            with open(self.apps_json_path, "w", encoding="utf-8") as f:
                json.dump(self.apps_list, f, indent=4)
        except Exception as e:
            print("Error writing cache:", e)

    def run_scan_async(self, callback):
        t = threading.Thread(target=self._scan_thread_proc, args=(callback,), daemon=True)
        t.start()

    def _scan_thread_proc(self, callback):
        # Format preloaded paths for powershell
        preloaded_ps_items = []
        for app in self.preloaded_apps:
            path_escaped = app["path"].replace("\\", "\\\\")
            preloaded_ps_items.append(f'@{{name="{app["name"]}"; path="{path_escaped}"; emoji="{app["emoji"]}"}}')
            
        preloaded_ps_array = "@(\n    " + ",\n    ".join(preloaded_ps_items) + "\n)"
        
        ps_script_template = """
        Add-Type -AssemblyName System.Drawing
        $results = @()
        $cacheDir = "<CACHE_DIR>"
        
        # 1. Process Preloaded System Applications
        $preloaded = <PRELOADED_ARRAY>
        
        foreach ($app in $preloaded) {
            if (Test-Path $app.path) {
                $name = $app.name
                $path = $app.path
                $emoji = $app.emoji
                $safeName = $name -replace '[^a-zA-Z0-9_]', '_'
                $iconPath = Join-Path $cacheDir "$safeName.png"
                
                if (-not (Test-Path $iconPath)) {
                    try {
                        $icon = [System.Drawing.Icon]::ExtractAssociatedIcon($path)
                        if ($icon -ne $null) {
                            $bmp = $icon.ToBitmap()
                            $bmp.Save($iconPath, [System.Drawing.Imaging.ImageFormat]::Png)
                            $bmp.Dispose()
                            $icon.Dispose()
                        }
                    } catch {}
                }
                
                $results += [PSCustomObject]@{
                    name = $name
                    path = $path
                    icon = if (Test-Path $iconPath) { $iconPath } else { "" }
                    emoji = $emoji
                }
            }
        }

        # 2. Process Scanned Applications from Start Menu Shortcuts
        $paths = @(
            "$env:APPDATA\\Microsoft\\Windows\\Start Menu\\Programs",
            "$env:ProgramData\\Microsoft\\Windows\\Start Menu\\Programs"
        )
        
        foreach ($p in $paths) {
            if (Test-Path $p) {
                Get-ChildItem -Path $p -Filter *.lnk -Recurse | ForEach-Object {
                    $name = $_.BaseName
                    $lnkPath = $_.FullName
                    
                    # Prevent duplicates and filter unneeded setup files
                    $alreadyExists = $false
                    foreach ($r in $results) {
                        if ($r.name -eq $name) { $alreadyExists = $true; break }
                    }
                    
                    if (-not $alreadyExists -and $name -notmatch 'uninstall|setup|help|read me|documentation') {
                        $safeName = $name -replace '[^a-zA-Z0-9_]', '_'
                        if ($safeName.Length -gt 50) { $safeName = $safeName.Substring(0, 50) }
                        $iconPath = Join-Path $cacheDir "$safeName.png"
                        
                        if (-not (Test-Path $iconPath)) {
                            try {
                                $icon = [System.Drawing.Icon]::ExtractAssociatedIcon($lnkPath)
                                if ($icon -ne $null) {
                                    $bmp = $icon.ToBitmap()
                                    $bmp.Save($iconPath, [System.Drawing.Imaging.ImageFormat]::Png)
                                    $bmp.Dispose()
                                    $icon.Dispose()
                                }
                            } catch {}
                        }
                        
                        $results += [PSCustomObject]@{
                            name = $name
                            path = $lnkPath
                            icon = if (Test-Path $iconPath) { $iconPath } else { "" }
                            emoji = "🖥️"
                        }
                    }
                }
            }
        }
        $results | ConvertTo-Json -Compress
        """
        ps_script = ps_script_template.replace("<CACHE_DIR>", self.cache_dir.replace("\\", "\\\\")).replace("<PRELOADED_ARRAY>", preloaded_ps_array)

        try:
            res = subprocess.run(
                ["powershell", "-NoProfile", "-Command", ps_script],
                capture_output=True,
                text=True,
                encoding="utf-8",
                creationflags=subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0
            )
            if res.returncode == 0 and res.stdout.strip():
                new_apps = json.loads(res.stdout)
                
                # Split preloaded and scanned to keep preloaded at the top of lists
                preload_names = [a["name"] for a in self.preloaded_apps]
                preloaded_detected = [a for a in new_apps if a["name"] in preload_names]
                scanned_detected = [a for a in new_apps if a["name"] not in preload_names]
                
                # Sort scanned apps alphabetically
                scanned_detected.sort(key=lambda x: x["name"].lower())
                
                # Combine (preloaded first)
                self.apps_list = preloaded_detected + scanned_detected
                self.save_cache()
        except Exception as e:
            print("Background scanning exception:", e)
            
        callback(self.apps_list)

class StartMenuLauncher:
    def __init__(self, root):
        self.root = root
        self.root.title("Start Menu")
        self.root.geometry("480x600")
        self.root.configure(bg=COLOR_BG_START)
        self.root.resizable(False, False)
        
        # Center the window
        self.center_window(480, 600)
        
        # Scanner & App Lists
        self.scanner = AppScanner(".icon_cache")
        self.apps_list = self.scanner.apps_list
        self.photo_images = {}
        
        # States
        self.view_mode = "pinned" # "pinned", "all_apps", "search"
        self.search_query = tk.StringVar()
        self.search_query.trace_add("write", self.on_search_change)
        
        self.setup_ui()
        
        # Launch background scan
        self.scanner.run_scan_async(self.on_scan_completed)

    def center_window(self, width, height):
        screen_width = self.root.winfo_screenwidth()
        screen_height = self.root.winfo_screenheight()
        x = (screen_width - width) // 2
        y = (screen_height - height) // 2
        self.root.geometry(f"{width}x{height}+{x}+{y}")

    def on_scan_completed(self, new_apps_list):
        self.apps_list = new_apps_list
        self.root.after(0, self.refresh_view)

    def refresh_view(self):
        if self.view_mode == "pinned":
            self.render_pinned_apps()
        elif self.view_mode == "all_apps":
            self.render_all_apps()
        elif self.view_mode == "search":
            self.on_search_change()

    def setup_ui(self):
        # Main Padding Frame
        self.main_container = tk.Frame(self.root, bg=COLOR_BG_START, padx=20, pady=20)
        self.main_container.pack(fill=tk.BOTH, expand=True)
        
        # 1. Search Box
        search_container = tk.Frame(self.main_container, bg=COLOR_BG_CARD, bd=0)
        search_container.pack(fill=tk.X, pady=(0, 15))
        
        search_icon = tk.Label(
            search_container, text="🔍", font=(FONT_FAMILY, 11), bg=COLOR_BG_CARD, fg=COLOR_TEXT_MUTED
        )
        search_icon.pack(side=tk.LEFT, padx=(12, 5), pady=8)
        
        self.search_entry = tk.Entry(
            search_container, 
            textvariable=self.search_query, 
            font=(FONT_FAMILY, 10), 
            bg=COLOR_BG_CARD, 
            fg=COLOR_TEXT_PRIMARY, 
            insertbackground=COLOR_TEXT_PRIMARY,
            bd=0, 
            highlightthickness=0
        )
        self.search_entry.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=5, pady=8)
        self.search_entry.bind("<Escape>", lambda e: self.root.quit())
        self.search_entry.bind("<Return>", self.on_search_submit)
        
        # Search placeholder
        self.search_entry.insert(0, "Type to search...")
        self.search_entry.configure(fg=COLOR_TEXT_MUTED)
        self.search_entry.bind("<FocusIn>", self.clear_placeholder)
        self.search_entry.bind("<FocusOut>", self.restore_placeholder)

        # 2. Main content viewport
        self.content_area = tk.Frame(self.main_container, bg=COLOR_BG_START)
        self.content_area.pack(fill=tk.BOTH, expand=True)
        
        # 3. Bottom Profile Bar
        self.bottom_bar = tk.Frame(self.main_container, bg=COLOR_BG_START)
        self.bottom_bar.pack(side=tk.BOTTOM, fill=tk.X, pady=(15, 0))
        
        divider = tk.Frame(self.bottom_bar, bg=COLOR_BORDER, height=1)
        divider.pack(side=tk.TOP, fill=tk.X, pady=(0, 10))
        
        # User profile mock
        profile_frame = tk.Frame(self.bottom_bar, bg=COLOR_BG_START)
        profile_frame.pack(side=tk.LEFT, fill=tk.Y)
        
        avatar = tk.Label(
            profile_frame, text="👤", font=(FONT_FAMILY, 13), bg=COLOR_BG_CARD, fg=COLOR_TEXT_PRIMARY, width=2
        )
        avatar.pack(side=tk.LEFT, padx=(0, 10))
        
        profile_name = tk.Label(
            profile_frame, text="Guest User", font=(FONT_FAMILY, 9, "bold"), bg=COLOR_BG_START, fg=COLOR_TEXT_PRIMARY
        )
        profile_name.pack(side=tk.LEFT)
        
        # Exit power button
        self.power_btn = tk.Label(
            self.bottom_bar, text="🔌", font=(FONT_FAMILY, 12), bg=COLOR_BG_START, fg=COLOR_TEXT_PRIMARY, cursor="hand2", padx=10, pady=5
        )
        self.power_btn.pack(side=tk.RIGHT)
        self.power_btn.bind("<Button-1>", self.power_menu_popup)
        self.power_btn.bind("<Enter>", lambda e: self.power_btn.configure(bg=COLOR_BG_CARD, fg="#ef4444"))
        self.power_btn.bind("<Leave>", lambda e: self.power_btn.configure(bg=COLOR_BG_START, fg=COLOR_TEXT_PRIMARY))
        
        # Load initial pinned list
        self.render_pinned_apps()

    def clear_placeholder(self, event):
        if self.search_entry.get() == "Type to search...":
            self.search_entry.delete(0, tk.END)
            self.search_entry.configure(fg=COLOR_TEXT_PRIMARY)

    def restore_placeholder(self, event):
        if not self.search_entry.get().strip():
            self.search_entry.delete(0, tk.END)
            self.search_entry.insert(0, "Type to search...")
            self.search_entry.configure(fg=COLOR_TEXT_MUTED)

    def get_app_icon(self, app):
        """Loads and returns PhotoImage for the app, falling back to its default emoji symbol."""
        icon_path = app.get("icon")
        emoji = app.get("emoji", "🖥️")
        
        if not icon_path or not os.path.exists(icon_path):
            return emoji
            
        if icon_path in self.photo_images:
            return self.photo_images[icon_path]
            
        try:
            img = tk.PhotoImage(file=icon_path)
            self.photo_images[icon_path] = img
            return img
        except Exception:
            return emoji

    def render_pinned_apps(self):
        self.view_mode = "pinned"
        for w in self.content_area.winfo_children():
            w.destroy()
            
        # Grid Header
        header_bar = tk.Frame(self.content_area, bg=COLOR_BG_START)
        header_bar.pack(fill=tk.X, pady=(0, 10))
        
        lbl = tk.Label(header_bar, text="Pinned Applications", font=(FONT_FAMILY, 10, "bold"), bg=COLOR_BG_START, fg=COLOR_TEXT_PRIMARY)
        lbl.pack(side=tk.LEFT)
        
        btn_all = tk.Label(header_bar, text="All Apps >", font=(FONT_FAMILY, 9), bg=COLOR_BG_START, fg=COLOR_TEXT_MUTED, cursor="hand2")
        btn_all.pack(side=tk.RIGHT)
        btn_all.bind("<Button-1>", lambda e: self.render_all_apps())
        btn_all.bind("<Enter>", lambda e: btn_all.configure(fg=COLOR_TEXT_PRIMARY))
        btn_all.bind("<Leave>", lambda e: btn_all.configure(fg=COLOR_TEXT_MUTED))
        
        # Grid layout
        grid_frame = tk.Frame(self.content_area, bg=COLOR_BG_START)
        grid_frame.pack(fill=tk.BOTH, expand=True)
        
        # Display first 12 apps (usually the preloaded system apps)
        pinned_list = self.apps_list[:12]
        
        columns = 3
        for i, app in enumerate(pinned_list):
            row = i // columns
            col = i % columns
            
            card = tk.Frame(grid_frame, bg=COLOR_BG_START, cursor="hand2")
            card.grid(row=row, column=col, padx=4, pady=8, sticky="nsew")
            grid_frame.grid_columnconfigure(col, weight=1, uniform="equal")
            
            icon_obj = self.get_app_icon(app)
            if isinstance(icon_obj, tk.PhotoImage):
                icon_lbl = tk.Label(card, image=icon_obj, bg=COLOR_BG_START)
            else:
                icon_lbl = tk.Label(card, text=icon_obj, font=(FONT_FAMILY, 22), bg=COLOR_BG_START, fg=COLOR_TEXT_PRIMARY)
            icon_lbl.pack(pady=(5, 2))
            
            display_name = app["name"]
            if len(display_name) > 15:
                display_name = display_name[:12] + "..."
            name_lbl = tk.Label(card, text=display_name, font=(FONT_FAMILY, 9), bg=COLOR_BG_START, fg=COLOR_TEXT_PRIMARY)
            name_lbl.pack(pady=(0, 5))
            
            self.bind_app_launch(card, icon_lbl, name_lbl, app)

    def render_all_apps(self):
        self.view_mode = "all_apps"
        for w in self.content_area.winfo_children():
            w.destroy()
            
        header_bar = tk.Frame(self.content_area, bg=COLOR_BG_START)
        header_bar.pack(fill=tk.X, pady=(0, 10))
        
        btn_back = tk.Label(header_bar, text="< Back", font=(FONT_FAMILY, 9), bg=COLOR_BG_START, fg=COLOR_TEXT_MUTED, cursor="hand2")
        btn_back.pack(side=tk.LEFT)
        btn_back.bind("<Button-1>", lambda e: self.render_pinned_apps())
        btn_back.bind("<Enter>", lambda e: btn_back.configure(fg=COLOR_TEXT_PRIMARY))
        btn_back.bind("<Leave>", lambda e: btn_back.configure(fg=COLOR_TEXT_MUTED))
        
        lbl = tk.Label(header_bar, text="All Applications", font=(FONT_FAMILY, 10, "bold"), bg=COLOR_BG_START, fg=COLOR_TEXT_PRIMARY)
        lbl.pack(side=tk.LEFT, padx=15)
        
        # Scroll view
        scroll_frame = ScrollableFrame(self.content_area, bg=COLOR_BG_START)
        scroll_frame.pack(fill=tk.BOTH, expand=True)
        
        # Group letters
        last_letter = ""
        for app in self.apps_list:
            first_char = app["name"][0].upper()
            if not first_char.isalpha():
                first_char = "#"
                
            if first_char != last_letter:
                last_letter = first_char
                grp_lbl = tk.Label(
                    scroll_frame.scrollable_frame, 
                    text=last_letter, 
                    font=(FONT_FAMILY, 11, "bold"), 
                    bg=COLOR_BG_START, 
                    fg=COLOR_ACCENT, 
                    anchor="w"
                )
                grp_lbl.pack(fill=tk.X, padx=10, pady=(8, 2))
                
            row = tk.Frame(scroll_frame.scrollable_frame, bg=COLOR_BG_START, cursor="hand2")
            row.pack(fill=tk.X, padx=5, pady=2)
            
            icon_obj = self.get_app_icon(app)
            if isinstance(icon_obj, tk.PhotoImage):
                icon_lbl = tk.Label(row, image=icon_obj, bg=COLOR_BG_START)
            else:
                icon_lbl = tk.Label(row, text=icon_obj, font=(FONT_FAMILY, 16), bg=COLOR_BG_START, fg=COLOR_TEXT_PRIMARY)
            icon_lbl.pack(side=tk.LEFT, padx=(10, 10), pady=4)
            
            name_lbl = tk.Label(row, text=app["name"], font=(FONT_FAMILY, 9), bg=COLOR_BG_START, fg=COLOR_TEXT_PRIMARY)
            name_lbl.pack(side=tk.LEFT, pady=4)
            
            self.bind_app_launch(row, icon_lbl, name_lbl, app)

    def bind_app_launch(self, frame, icon_lbl, name_lbl, app):
        def on_enter(e):
            frame.configure(bg=COLOR_BG_CARD)
            icon_lbl.configure(bg=COLOR_BG_CARD)
            name_lbl.configure(bg=COLOR_BG_CARD)
            
        def on_leave(e):
            frame.configure(bg=COLOR_BG_START)
            icon_lbl.configure(bg=COLOR_BG_START)
            name_lbl.configure(bg=COLOR_BG_START)
            
        def on_click(e):
            self.launch_application(app)

        for w in [frame, icon_lbl, name_lbl]:
            w.bind("<Enter>", on_enter)
            w.bind("<Leave>", on_leave)
            w.bind("<Button-1>", on_click)

    def launch_application(self, app):
        try:
            os.startfile(app["path"])
        except Exception as e:
            # Fallback to direct name execute if full path resolution fails
            try:
                os.startfile(os.path.basename(app["path"]))
            except Exception as e2:
                messagebox.showerror(
                    "Execution Error", 
                    f"Could not open program:\n{app['name']}\n\nError details:\n{e2}"
                )

    def on_search_change(self, *args):
        query = self.search_query.get().strip().lower()
        if query == "type to search...":
            return
            
        if not query:
            if self.view_mode == "search":
                self.render_pinned_apps()
            return
            
        self.view_mode = "search"
        matched_apps = [app for app in self.apps_list if query in app["name"].lower()]
        
        for w in self.content_area.winfo_children():
            w.destroy()
            
        header_bar = tk.Frame(self.content_area, bg=COLOR_BG_START)
        header_bar.pack(fill=tk.X, pady=(0, 10))
        
        lbl = tk.Label(header_bar, text=f"Search Results ({len(matched_apps)})", font=(FONT_FAMILY, 10, "bold"), bg=COLOR_BG_START, fg=COLOR_TEXT_PRIMARY)
        lbl.pack(side=tk.LEFT)
        
        scroll_frame = ScrollableFrame(self.content_area, bg=COLOR_BG_START)
        scroll_frame.pack(fill=tk.BOTH, expand=True)
        
        if not matched_apps:
            lbl_empty = tk.Label(
                scroll_frame.scrollable_frame, 
                text="No apps found matching search.", 
                font=(FONT_FAMILY, 10, "italic"), 
                bg=COLOR_BG_START, 
                fg=COLOR_TEXT_MUTED
            )
            lbl_empty.pack(pady=40)
            return

        for app in matched_apps:
            row = tk.Frame(scroll_frame.scrollable_frame, bg=COLOR_BG_START, cursor="hand2")
            row.pack(fill=tk.X, padx=5, pady=2)
            
            icon_obj = self.get_app_icon(app)
            if isinstance(icon_obj, tk.PhotoImage):
                icon_lbl = tk.Label(row, image=icon_obj, bg=COLOR_BG_START)
            else:
                icon_lbl = tk.Label(row, text=icon_obj, font=(FONT_FAMILY, 16), bg=COLOR_BG_START, fg=COLOR_TEXT_PRIMARY)
            icon_lbl.pack(side=tk.LEFT, padx=(10, 10), pady=4)
            
            name_lbl = tk.Label(row, text=app["name"], font=(FONT_FAMILY, 9), bg=COLOR_BG_START, fg=COLOR_TEXT_PRIMARY)
            name_lbl.pack(side=tk.LEFT, pady=4)
            
            self.bind_app_launch(row, icon_lbl, name_lbl, app)

    def on_search_submit(self, event):
        query = self.search_query.get().strip().lower()
        if query and query != "type to search...":
            matched_apps = [app for app in self.apps_list if query in app["name"].lower()]
            if matched_apps:
                self.launch_application(matched_apps[0])

    def power_menu_popup(self, event):
        menu = tk.Menu(self.root, tearoff=0, bg=COLOR_BG_START, fg=COLOR_TEXT_PRIMARY, activebackground=COLOR_ACCENT, bd=1)
        menu.add_command(label="🔄 Rescan Local Apps", command=self.rescan_apps)
        menu.add_separator()
        menu.add_command(label="❌ Shutdown", command=self.root.quit)
        menu.post(event.x_root, event.y_root)

    def rescan_apps(self):
        self.scanner.run_scan_async(self.on_scan_completed)
        messagebox.showinfo("System", "Rescanning local system apps...")

# Application main function
if __name__ == "__main__":
    root = tk.Tk()
    app = StartMenuLauncher(root)
    root.mainloop()
