<p align="center">
  <img src="assets/logo.svg" alt="Desktop Ghost logo" width="112" height="112" />
</p>

<h1 align="center">Desktop Ghost</h1>

<p align="center">
  <a href="README.md">English</a> · <strong>Italiano</strong>
</p>

<p align="center">
  Permetti a qualsiasi agente AI compatibile con MCP di vedere e usare le tue app Windows <strong>in background</strong>,<br/>
  senza spostare il mouse e senza interrompere quello che stai scrivendo.
</p>

<p align="center">
  <img alt="Piattaforma" src="https://img.shields.io/badge/platform-Windows%2010%2F11-0ea5e9" />
  <img alt="Compatibilità" src="https://img.shields.io/badge/compatibile%20con-qualsiasi%20agente%20MCP-8b5cf6" />
  <img alt="Pacchetti extra" src="https://img.shields.io/badge/pacchetti%20extra-nessuno-38bdf8" />
  <img alt="Licenza" src="https://img.shields.io/badge/licenza-MIT-22c55e" />
</p>

---

## Anteprima

<p align="center">
  <a href="assets/preview.mp4">
    <img src="assets/preview.webp" alt="Anteprima video di Desktop Ghost" width="840" />
  </a>
</p>

<p align="center">
  <a href="assets/preview.mp4">Guarda il video introduttivo di 30 secondi (in inglese, con audio)</a>
</p>

---

## Cosa fa

Di solito, quando un assistente AI vuole premere un pulsante in un'app del computer, deve prendere il controllo del mouse e della tastiera. **Desktop Ghost** evita tutto questo: lavora in modo discreto dietro le quinte, così puoi continuare a usare il PC normalmente.

<p align="center">
  <img src="assets/how-it-works-it.jpg" alt="Come funziona Desktop Ghost: la tua app attiva resta intoccata mentre l'agente AI vede e controlla un'app coperta in background" width="840" />
</p>

- **Vede qualsiasi finestra, anche se è coperta**: fa uno screenshot di un'app precisa senza portarla in primo piano.
- **Clicca, scorre e scrive in background**: preme pulsanti, riempie campi di testo, scorre le pagine e preme tasti direttamente nell'app scelta senza muovere il tuo cursore.
- **Non scrive sopra di te**: di default, se stai già scrivendo nello stesso identico campo di testo, l'assistente si ferma subito per non mescolare il suo testo con il tuo.
- **Veloce e reattivo**: resta pronto in background, così leggere pulsanti e campi di una finestra richiede una frazione di secondo invece di ricaricare tutto ogni volta. Può anche fare uno screenshot di conferma subito dopo un'azione.
- **Funziona con qualsiasi agente AI compatibile con MCP**: è un server MCP standard, quindi puoi collegarlo a qualsiasi assistente che supporta MCP.
- **Non lascia file inutili**: gli screenshot temporanei vengono cancellati da soli dopo 5 minuti (ne tiene al massimo 20) e rimossi quando il server si chiude.
- **Nulla di extra da installare**: usa solo Python e gli strumenti già inclusi in Windows.

## Quanto è veloce

In un test su Windows 11 con una finestra grande (`1936×1096`), le ottimizzazioni di Desktop Ghost hanno reso molto più rapide le operazioni principali:

<p align="center">
  <img src="assets/benchmarks-it.jpg" alt="Confronto velocità di Desktop Ghost: cattura di una finestra da 112 ms a 76 ms (~32% più veloce), lettura di pulsanti e campi dopo l'avvio da 517 ms a 17 ms (~30x più veloce)" width="840" />
</p>

## Avviso importante di sicurezza

> [!WARNING]
> **Leggi prima di installare.** Desktop Ghost permette a un assistente AI di vedere il tuo schermo e usare le tue app desktop con gli **stessi permessi del tuo utente Windows**.
>
> Questo significa che l'AI può potenzialmente:
> - **Vedere informazioni sensibili** negli screenshot (anche da finestre coperte da altre app), come **password, gestori di password, app della banca, dati di carte, chat private, email e documenti riservati**.
> - **Cliccare, scrivere e premere tasti nelle tue app**, incluse azioni che non si possono annullare come confermare pagamenti, inviare messaggi, eliminare file o cambiare impostazioni.
>
> **Come proteggerti:**
> - **Chiudi le app sensibili** (banca, gestore password, email, documenti privati) prima di far usare il desktop all'AI.
> - **Non lasciarlo lavorare senza supervisione** e controlla sempre quali azioni vuole fare prima di confermarle.
> - **Non scrivere password o codici segreti** nelle richieste e non tenerli visibili in finestre aperte.
> - Per una separazione più sicura, usa le app da automatizzare dentro **Windows Sandbox** o una **macchina virtuale** senza account personali né password salvate.
> - Per segnalare un problema di sicurezza, vedi [SECURITY.md](SECURITY.md).

## Installazione

Assicurati di avere **Windows 10 o 11** e **Python 3** installato (PowerShell è già incluso in Windows). Non serve installare librerie esterne.

### Qualsiasi agente AI compatibile con MCP

1. Scarica il repository in una cartella a tua scelta:

```powershell
git clone https://github.com/PacostaStich/desktop-ghost.git
```

2. Aggiungi il server al file di configurazione MCP del tuo agente AI, sostituendo `<percorso-desktop-ghost>` con la cartella in cui l'hai scaricato:

```json
{
  "mcpServers": {
    "desktop-ghost": {
      "command": "python",
      "args": ["<percorso-desktop-ghost>/server/desktop_ghost_mcp.py"]
    }
  }
}
```

### Antigravity (riconoscimento automatico)

Scarica il repository direttamente nella cartella dei plugin di Antigravity:

```powershell
git clone https://github.com/PacostaStich/desktop-ghost.git "$env:USERPROFILE\.gemini\config\plugins\desktop-ghost"
```

Antigravity lo riconosce automaticamente, senza altre configurazioni.

## Azioni disponibili

Una volta installato, l'assistente può eseguire queste azioni sulle tue app desktop:

| Azione | Cosa fa |
| :--- | :--- |
| `list_windows` | Elenca tutte le finestre aperte e visibili con titolo e posizione |
| `get_active_window` | Controlla qual è la finestra attiva e dov'è il mouse (sola lettura) |
| `capture_window` | Fa uno screenshot di una finestra, anche se è coperta da altre |
| `capture_screen` | Fa uno screenshot di tutto lo schermo o di una zona precisa |
| `ui_tree` | Legge gli elementi di una finestra (pulsanti, menu, campi di testo, etichette) |
| `ui_invoke` | Preme un pulsante, attiva un'opzione, seleziona una voce o apre un menu |
| `ui_set_text` | Scrive del testo direttamente in un campo |
| `bg_click` | Invia un clic sinistro, destro, centrale o doppio clic in un punto della finestra |
| `bg_scroll` | Scorre in alto o in basso dentro una finestra |
| `bg_type` | Scrive del testo direttamente dentro una finestra |
| `bg_key` | Preme un tasto come Invio, Tab, Esc, frecce o F1–F12 |

Le azioni principali (`ui_invoke`, `ui_set_text`, `bg_click`, `bg_key`) possono anche scattare subito uno screenshot di verifica per controllare che tutto sia andato a buon fine.

## Cosa aspettarsi (limiti)

Windows ha **un solo cursore del mouse e una sola tastiera attivi** alla volta.

- Desktop Ghost **non crea un secondo puntatore reale del mouse**: invia le azioni direttamente alle app in background usando le funzioni integrate di Windows.
- La maggior parte delle app normali funziona bene (Esplora file, Office, Impostazioni, programmi Windows standard, ecc.).
- **Alcune app potrebbero non rispondere in background**: videogiochi, app 3D o basate su grafica pesante e alcune app in stile browser (come Chrome o app Electron) possono ignorare clic e tasti se non sono in primo piano.
- Per i **siti web**, è meglio usare gli strumenti browser integrati.
- Se serve una separazione completa al 100% con mouse e tastiera indipendenti per ogni app, conviene usare **Windows Sandbox** o una **macchina virtuale**.

## Licenza

Licenza MIT — vedi [LICENSE](LICENSE).
