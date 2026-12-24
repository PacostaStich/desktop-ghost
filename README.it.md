<p align="center">
  <img src="assets/logo.svg" alt="Desktop Ghost logo" width="112" height="112" />
</p>

<h1 align="center">Desktop Ghost</h1>

<p align="center">
  <a href="README.md">English</a> · <strong>Italiano</strong>
</p>

<p align="center">
  Plugin Antigravity per Windows per vedere lo schermo e interagire con applicazioni desktop <strong>in background</strong>,<br/>
  senza spostare il cursore del mouse né rubare il focus della tastiera all'utente.
</p>

<p align="center">
  <img alt="Platform" src="https://img.shields.io/badge/platform-Windows%2010%2F11-0ea5e9" />
  <img alt="Python" src="https://img.shields.io/badge/python-3.x%20(zero%20pip%20deps)-38bdf8" />
  <img alt="MCP" src="https://img.shields.io/badge/MCP-stdio%20server-a855f7" />
  <img alt="License" src="https://img.shields.io/badge/license-MIT-22c55e" />
</p>

---

## Caratteristiche principali

- **Zero dipendenze pip esterne**: server MCP stdio in Python puro (`ctypes` + stdlib) con worker UI Automation PowerShell integrato in Windows (`.NET System.Windows.Automation`).
- **Cattura non invasiva**: cattura finestre specifiche in PNG tramite `PrintWindow` (`PW_RENDERFULLCONTENT`) **anche se coperte da altre finestre**, con fallback opzionale `BitBlt`.
- **Input mirato in background** (mai `SendInput`, `SetCursorPos` o `SetForegroundWindow`):
  - **UI Automation**: `ui_tree`, `ui_invoke`, `ui_set_text` su controlli Win32, WPF, WinForms, WinUI, Explorer, Office, app GPUI, ecc.
  - **Win32 Window Messages (`PostMessageW`)**: `bg_click`, `bg_scroll`, `bg_type`, `bg_key` inviati direttamente all'`HWND` target.
- **Ottimizzato per bassa latenza**:
  - Worker PowerShell persistente (JSON line-by-line su `stdin`/`stdout`) con riavvio automatico in caso di crash e chiusura pulita (`atexit`).
  - `CacheRequest` su UI Automation e `include_patterns` opt-in (default `false`).
  - Encoding PNG veloce (`zlib.compress(..., level=1)`).
  - Tool principali configurati con `eager: true` e parametro opzionale `capture_after: true` per verificare le azioni in un solo round-trip.
- **Pulizia automatica degli screenshot**: i PNG temporanei in `%TEMP%\desktop-ghost-captures` vengono rimossi automaticamente dopo 5 minuti (`TTL=300s`), oltre i 20 file più recenti e alla chiusura del server (`atexit`).

## Benchmark (Windows 11, finestra `1936×1096`)

| Operazione | Prima (spawn PS + zlib 6) | Dopo (worker persistente + CacheRequest + zlib 1) | Guadagno |
| :--- | ---: | ---: | :--- |
| `capture_window` | `112,4 ms` | `76,0 ms` | **-32,4%** |
| `ui_tree` (chiamate successive) | `516,6 ms` | **`16,9 ms`** | **~30,6× più veloce** |

## Installazione

Clona la repository nella cartella plugin di Antigravity:

```powershell
git clone https://github.com/PacostaStich/desktop-ghost.git "$env:USERPROFILE\.gemini\config\plugins\desktop-ghost"
```

Requisiti:
- Windows 10/11
- Python 3.x nel `PATH`
- Windows PowerShell 5.1 (`.NET Framework` integrato)

Una volta clonata, Antigravity scopre il plugin automaticamente e registra il server MCP `desktop-ghost_desktop`.

## Strumenti MCP (`desktop-ghost_desktop`)

| Tool | Eager | Descrizione |
| :--- | :---: | :--- |
| `list_windows` | ✓ | Elenca le finestre top-level visibili (`hwnd`, titolo, processo, classe, coordinate) |
| `get_active_window` |  | Legge finestra attiva e posizione corrente del cursore (sola lettura) |
| `capture_window` | ✓ | Cattura una finestra in PNG anche se coperta (`PrintWindow`) |
| `capture_screen` |  | Cattura lo schermo intero o una regione in PNG |
| `ui_tree` | ✓ | Ispeziona l'albero UI Automation con `CacheRequest` (`include_patterns` opzionale) |
| `ui_invoke` | ✓ | Esegue Invoke/Toggle/Select/Expand via UIA (`capture_after` opzionale) |
| `ui_set_text` |  | Imposta il testo via UIA `ValuePattern` (`capture_after` opzionale) |
| `bg_click` | ✓ | Click sinistro/destro/centrale o doppio click via `PostMessageW` (`capture_after` opzionale) |
| `bg_scroll` |  | Scroll verticale (`WM_MOUSEWHEEL`) via `PostMessageW` |
| `bg_type` |  | Testo Unicode (`WM_CHAR`) via `PostMessageW` |
| `bg_key` | ✓ | Tasto singolo (`enter`, `tab`, `esc`, frecce, `f1`–`f12`, ecc.) via `PostMessageW` (`capture_after` opzionale) |

## Limiti reali su Windows

Su una singola sessione desktop interattiva (`WinSta0\Default`), Windows permette **un solo cursore fisico e un solo focus di tastiera**.

- Questo plugin **non crea un secondo cursore fisico del sistema operativo**: agisce in background tramite UI Automation e messaggi Win32 mirati.
- Alcune app GPU/DirectX (giochi) o viste Chromium/Electron restrittive possono ignorare `PostMessageW` senza focus.
- Per applicazioni web è consigliato usare gli strumenti browser integrati (o Chrome DevTools).
- Per isolamento totale al 100% con cursore e tastiera separati su qualsiasi app serve una sessione isolata (es. Windows Sandbox o una VM).

## Licenza

Distribuito sotto licenza [MIT](LICENSE).
