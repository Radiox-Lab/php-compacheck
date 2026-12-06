import json
import os
import queue
import subprocess
import sys
import tempfile
import threading
import webbrowser
from datetime import datetime
from pathlib import Path
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

if getattr(sys, 'frozen', False):
    ROOT_DIR = Path(sys.executable).resolve().parent
else:
    ROOT_DIR = Path(__file__).resolve().parents[1]
PHP = ROOT_DIR / 'runtime' / 'php.exe'
PHPCS = ROOT_DIR / 'tools' / 'vendor' / 'bin' / 'phpcs'
PHP_STANDARD = ROOT_DIR / 'tools' / 'vendor' / 'phpcompatibility' / 'php-compatibility' / 'PHPCompatibility'

VERSIONS = ['7.3', '7.4', '8.0', '8.1', '8.2', '8.3', '8.4', '8.5']
DEFAULT_EXCLUDES = 'vendor;cache;tmp;temp;node_modules;.git'

class CheckerApp:
    def __init__(self, root):
        self.root = root
        root.title('PHP Compatibility Checker')
        root.geometry('760x560')
        root.minsize(680, 480)
        self.project = tk.StringVar()
        self.target = tk.StringVar(value='8.3')
        self.excludes = tk.StringVar(value=DEFAULT_EXCLUDES)
        self.status = tk.StringVar(value='Připraveno.')
        self.q = queue.Queue()
        self._build()
        self._check_installation()
        self.root.after(150, self._poll)

    def _build(self):
        outer = ttk.Frame(self.root, padding=16)
        outer.pack(fill='both', expand=True)
        ttk.Label(outer, text='PHP Compatibility Checker', font=('Segoe UI', 16, 'bold')).pack(anchor='w')
        ttk.Label(outer, text='Kontrola PHP zdrojových souborů proti zvolené verzi PHP.', foreground='#555').pack(anchor='w', pady=(2, 14))

        ttk.Label(outer, text='Adresář projektu').pack(anchor='w')
        row = ttk.Frame(outer)
        row.pack(fill='x', pady=(4, 12))
        ttk.Entry(row, textvariable=self.project).pack(side='left', fill='x', expand=True)
        ttk.Button(row, text='Vybrat…', command=self._browse).pack(side='left', padx=(8, 0))

        options = ttk.Frame(outer)
        options.pack(fill='x', pady=(0, 10))
        ttk.Label(options, text='Cílová verze PHP').grid(row=0, column=0, sticky='w')
        ttk.Combobox(options, textvariable=self.target, values=VERSIONS, state='readonly', width=9).grid(row=1, column=0, sticky='w', pady=(4, 0))
        ttk.Label(options, text='Vynechat adresáře (oddělené středníkem)').grid(row=0, column=1, sticky='w', padx=(24, 0))
        ttk.Entry(options, textvariable=self.excludes).grid(row=1, column=1, sticky='ew', padx=(24, 0), pady=(4, 0))
        options.columnconfigure(1, weight=1)

        buttons = ttk.Frame(outer)
        buttons.pack(fill='x', pady=(2, 12))
        self.run_button = ttk.Button(buttons, text='Spustit kontrolu', command=self._start)
        self.run_button.pack(side='left')
        self.open_button = ttk.Button(buttons, text='Otevřít poslední report', command=self._open_report, state='disabled')
        self.open_button.pack(side='left', padx=8)

        self.progress = ttk.Progressbar(outer, mode='indeterminate')
        self.progress.pack(fill='x', pady=(0, 8))
        ttk.Label(outer, textvariable=self.status).pack(anchor='w')
        ttk.Label(outer, text='Průběh a diagnostika', font=('Segoe UI', 10, 'bold')).pack(anchor='w', pady=(12, 4))
        self.log = tk.Text(outer, height=13, wrap='word', state='disabled', font=('Consolas', 9))
        self.log.pack(fill='both', expand=True)
        ttk.Label(outer, text='Kontrola je statická: upozorní na známé nekompatibility, ale nenahrazuje test webu na cílovém PHP.', foreground='#666', wraplength=700).pack(anchor='w', pady=(10, 0))

    def _check_installation(self):
        if not PHP.exists() or not PHPCS.exists() or not PHP_STANDARD.exists():
            self._write('Chybí analytické nástroje. Tato vývojová verze musí být sestavena pomocí build_windows.bat nebo GitHub Actions.')
            self.status.set('Není připraven analytický runtime.')
        else:
            self._write('Analytické nástroje nalezeny.')

    def _browse(self):
        path = filedialog.askdirectory(title='Vyber adresář webu')
        if path:
            self.project.set(path)

    def _write(self, text):
        self.log.configure(state='normal')
        self.log.insert('end', text + '\n')
        self.log.see('end')
        self.log.configure(state='disabled')

    def _start(self):
        folder = Path(self.project.get().strip())
        if not folder.is_dir():
            messagebox.showerror('Chybí adresář', 'Nejdřív vyber platný adresář projektu.')
            return
        if not PHP.exists() or not PHPCS.exists() or not PHP_STANDARD.exists():
            messagebox.showerror('Chybí nástroje', 'V balíčku nejsou přítomné PHP a PHP_CodeSniffer. Použij připravený build pro Windows.')
            return
        self.run_button.configure(state='disabled')
        self.progress.start(10)
        self.status.set('Probíhá kontrola…')
        self._write(f'\n[{datetime.now():%Y-%m-%d %H:%M:%S}] Kontrola: {folder} → PHP {self.target.get()}')
        threading.Thread(target=self._worker, args=(folder, self.target.get(), self.excludes.get()), daemon=True).start()

    def _worker(self, folder, target, excludes):
        try:
            with tempfile.TemporaryDirectory(prefix='phpcompat_') as td:
                report = Path(td) / 'report.json'
                # Enable legacy short PHP tags (<? ... ?>) for tokenization.
                # This affects the analyzer process only; the target hosting must
                # also have short_open_tag enabled, or the source should be modernized.
                cmd = [str(PHP), '-d', 'short_open_tag=1', str(PHPCS),
                       '--standard=' + str(PHP_STANDARD), '--runtime-set', 'testVersion', target,
                       '--report=json', f'--report-file={report}', '--extensions=php,inc,phtml',
                       '--ignore=' + ','.join(x.strip() for x in excludes.split(';') if x.strip()), str(folder)]
                proc = subprocess.run(cmd, cwd=str(ROOT_DIR), capture_output=True, text=True, errors='replace', timeout=1800)
                data = {}
                if report.exists():
                    data = json.loads(report.read_text(encoding='utf-8', errors='replace'))
                self.q.put(('done', data, proc.returncode, proc.stdout, proc.stderr, target, str(folder)))
        except Exception as exc:
            self.q.put(('error', str(exc)))

    def _poll(self):
        try:
            while True:
                item = self.q.get_nowait()
                if item[0] == 'error':
                    self._write('CHYBA: ' + item[1])
                    self.status.set('Kontrola skončila chybou.')
                else:
                    _, data, code, stdout, stderr, target, folder = item
                    self._finish(data, code, stdout, stderr, target, folder)
        except queue.Empty:
            pass
        self.root.after(150, self._poll)

    def _finish(self, data, code, stdout, stderr, target, folder):
        self.progress.stop()
        self.run_button.configure(state='normal')
        files = data.get('files', {}) if isinstance(data, dict) else {}
        messages = []
        for filename, details in files.items():
            for msg in details.get('messages', []):
                messages.append({'file': filename, **msg})
        errors = sum(1 for m in messages if m.get('type') == 'ERROR')
        warnings = sum(1 for m in messages if m.get('type') == 'WARNING')
        report_path = Path(folder) / f'php-compatibility-{target.replace(".", "_")}.html'
        self._write(f'Hotovo. Nalezeno: {errors} chyb, {warnings} upozornění. Souborů s nálezy: {len(set(m["file"] for m in messages))}.')
        if stderr.strip():
            self._write('Diagnostika nástroje: ' + stderr.strip()[:2000])
        html = self._make_html(folder, target, messages, code, stdout, stderr)
        report_path.write_text(html, encoding='utf-8')
        self.last_report = report_path
        self.open_button.configure(state='normal')
        self.status.set(f'Hotovo: {errors} chyb, {warnings} upozornění. Report: {report_path.name}')
        self._write(f'HTML report uložen: {report_path}')
        webbrowser.open(report_path.as_uri())

    def _make_html(self, folder, target, messages, code, stdout, stderr):
        import html
        rows = []
        for m in sorted(messages, key=lambda x: (x.get('file', ''), x.get('line', 0))):
            typ = html.escape(str(m.get('type', '')))
            rows.append('<tr><td>' + typ + '</td><td>' + html.escape(str(m.get('file', ''))) + '</td><td>' +
                        html.escape(str(m.get('line', ''))) + '</td><td>' + html.escape(str(m.get('source', ''))) +
                        '</td><td>' + html.escape(str(m.get('message', ''))) + '</td></tr>')
        if not rows:
            rows.append('<tr><td colspan="5">Nebyly nalezeny žádné problémy.</td></tr>')
        return '''<!doctype html><html lang="cs"><meta charset="utf-8"><title>PHP Compatibility report</title>
<style>body{font:14px Segoe UI,Arial;margin:28px;color:#222}table{border-collapse:collapse;width:100%}th,td{border:1px solid #ddd;padding:8px;text-align:left;vertical-align:top}th{background:#eee}tr:nth-child(even){background:#fafafa}.ERROR{color:#b00020;font-weight:bold}.WARNING{color:#8a5700;font-weight:bold}code{white-space:pre-wrap}</style>
<h1>PHP Compatibility report</h1><p><b>Projekt:</b> ''' + __import__('html').escape(str(folder)) + '''<br><b>Cílová verze:</b> PHP ''' + target + '''<br><b>Vygenerováno:</b> ''' + datetime.now().strftime('%Y-%m-%d %H:%M:%S') + '''</p>
<p>Report z PHPCompatibility / PHP_CodeSniffer. Nález je potřeba posoudit v kontextu aplikace.</p><table><thead><tr><th>Typ</th><th>Soubor</th><th>Řádek</th><th>Kód pravidla</th><th>Popis</th></tr></thead><tbody>''' + ''.join(rows) + '''</tbody></table></html>'''

    def _open_report(self):
        path = getattr(self, 'last_report', None)
        if path and path.exists():
            webbrowser.open(path.as_uri())

if __name__ == '__main__':
    root = tk.Tk()
    try:
        ttk.Style().theme_use('vista')
    except tk.TclError:
        pass
    CheckerApp(root)
    root.mainloop()
