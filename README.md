# PS3 Eye Revival

**Driver e companion open source per la PlayStation Eye (PS3 Eye, USB `1415:2000`) su Windows 10/11 e Linux.**
La camera diventa una normale webcam per videochiamate, streaming e visione artificiale, e il suo array di
4 microfoni funziona come microfono di sistema. Su Windows non c'è nessun driver kernel da firmare: niente CL-Eye,
niente driver che si rompono a ogni aggiornamento.

*English summary: user-mode PS3 Eye driver for Windows 10/11 (WinUSB + libusb, 640×480@75 fps / 320×240@187 fps)
exposed as a "PS3 Eye Camera" DirectShow webcam usable in Zoom/Teams/Meet/Discord/OBS, plus a companion app and
Linux PipeWire/udev setup for the 4-mic array. GPL-2.0-or-later.*

![Il companion: modalità, controlli immagine, anteprima dal vivo e livelli dei 4 microfoni](docs/companion.png)

---

## Cosa ottieni

| | Windows 10 / 11 | Linux |
|---|---|---|
| Webcam nelle videochiamate | ✅ dispositivo **"PS3 Eye Camera"** | ✅ driver del kernel `gspca_ov534` (già incluso) |
| Massima velocità | 640×480 @ **75 fps**, 320×240 @ **187 fps** (misurati, 0 frame persi) | 640×480 @ 60 fps (kernel); 75 fps con il driver di questo progetto |
| Microfono (4 capsule) | ✅ driver audio Microsoft integrato | ✅ + **"PS3 Eye Microphone"**: riduzione rumore, guadagno automatico, cancellazione eco |
| Controlli immagine | companion: esposizione, guadagno, bilanciamento bianco, R/G/B, luminosità, contrasto, gamma, specchio | companion (via `v4l2-ctl`) |
| Impostazioni persistenti | ✅ | ✅ riapplicate a ogni collegamento |

Su Windows la camera è un dispositivo DirectShow, lo stesso tipo della camera virtuale di OBS: la vedono **Zoom,
Microsoft Teams, Google Meet / Jitsi / WhatsApp Web in Chrome ed Edge, Discord, Skype, OBS Studio** e le altre app
DirectShow. (Verificato con un client DirectShow, OpenCV; le singole app per videochiamate vanno ancora confermate: segnalale nelle issue.)

---

## Windows: installazione

### Requisiti
- Windows 10 o 11 a 64 bit
- PS3 Eye collegata a una porta USB 2.0 o 3.x. Evita gli hub non alimentati: a 75 fps la camera usa quasi tutta la banda USB 2.0.
- Niente Python: lo zip di release contiene tutto.

### Passo 1: driver USB (una volta per PC, unico passaggio da amministratore)
L'interfaccia video della PS3 Eye non è una webcam standard (UVC): le serve il driver USB generico **WinUSB**,
firmato da Microsoft. Lo si associa con [Zadig](https://zadig.akeo.ie/):

1. Avvia Zadig e accetta la richiesta di Windows (UAC).
2. Apri il menu **Options** e attiva **List All Devices**.
3. Nel menu a tendina scegli **USB Camera-B4.09.24.1 (Interface 0)**.
   ⚠️ Solo *Interface 0*. Non scegliere il dispositivo composito né *Interface 1*, che è il microfono: perderesti l'audio.
4. Lascia **WinUSB** come driver e premi **Install Driver**.

La scelta resta salvata nel sistema: vale dopo i riavvii e su qualsiasi porta USB.

### Passo 2: webcam di sistema
1. Scarica `PS3Eye-windows.zip` dalla pagina [Releases](../../releases) ed estrailo.
2. Nella cartella estratta: clic destro su `install.ps1` → **Esegui con PowerShell**. Non servono privilegi di
   amministratore. In alternativa, da un terminale:
   ```powershell
   powershell -ExecutionPolicy Bypass -File .\install.ps1
   ```
3. Fine. Nelle app compare **"PS3 Eye Camera"** come videocamera e **"Microfono (USB Camera-B4.09.24.1)"** come microfono.

L'installazione copia i file in `%LOCALAPPDATA%\PS3Eye\app` (la cartella scaricata si può cancellare) e crea
nel menu Start il collegamento **PS3 Eye** (il companion). Il servizio parte con l'operazione pianificata
**PS3Eye Camera** all'accesso e allo sblocco del PC, e ogni 5 minuti viene controllato e riavviato se si è fermato.

> ⚠️ Esegui `install.ps1` da una normale finestra PowerShell o da Esplora file. Non usare il terminale integrato
> di app distribuite come pacchetto MSIX (alcuni IDE e assistenti AI): Windows ne "virtualizza" la cartella
> AppData. L'installazione sembra riuscita, ma dopo il riavvio non funziona nulla. Se lo rileva, l'installer si
> ferma con un messaggio.

**Disinstallazione:** `install.ps1 -Uninstall`. Per tornare al driver originale, in Gestione dispositivi disinstalla
"USB Camera-B4.09.24.1" (Interface 0) spuntando la rimozione del driver.

---

## Windows: uso

- **Nelle videochiamate**: scegli **PS3 Eye Camera** come videocamera. Il LED della camera si accende solo mentre
  un'app la sta usando; la camera va in pausa 3 secondi dopo che l'app la chiude.
- **Companion** (menu Start → *PS3 Eye*):
  - *Modalità*: da 640×480 @ 15–75 fps fino a 320×240 @ 30–187 fps. Se cambi la risoluzione, riavvia la
    videochiamata o l'app che sta usando la camera.
  - *Esposizione/guadagno auto* e *Bilanciamento bianco auto*: disattivali per regolare a mano Esposizione,
    Guadagno e i canali Rosso, Verde e Blu.
  - *Luminosità, Contrasto, Gamma*: applicati in tempo reale.
  - Anteprima dal vivo e livelli dei 4 microfoni (screenshot in cima alla pagina). L'anteprima è
    rallentata di proposito (~22 fps) per non pesare sulla CPU: la camera virtuale va comunque a piena velocità.

  Le impostazioni si salvano da sole e restano valide a ogni avvio.
- **Suggerimenti per l'audio nelle chiamate**: il microfono ha 4 canali e le app li uniscono da sole. Teams, Zoom e
  Meet applicano già riduzione del rumore e cancellazione dell'eco. Se il volume è basso:
  *Impostazioni → Sistema → Audio → Microfono (USB Camera…) → Volume*.

### Windows: problemi comuni

| Sintomo | Soluzione |
|---|---|
| "PS3 Eye Camera" non compare | Riesegui `install.ps1`; chiudi e riapri l'app. Le app a 32 bit non vedono la camera: servono app a 64 bit (Zoom, Teams e i browser lo sono). |
| Dopo il riavvio non funziona | In *Utilità di pianificazione* l'operazione **PS3Eye Camera** deve avere risultato `0x0` o `0x41301` (in esecuzione). `0x80070002` (file non trovato) significa che l'installazione è finita in un contenitore: riesegui `install.ps1` da una normale PowerShell (vedi l'avviso sopra). Il driver di Zadig resta valido dopo i riavvii e non c'entra. |
| Immagine nera o "camera non disponibile" | Controlla `%LOCALAPPDATA%\PS3Eye\service.log`. Se riporta "PS3 Eye non trovata", rifai il passo 1 (Zadig). |
| Il microfono è sparito | In Zadig era stata scelta l'interfaccia sbagliata: in Gestione dispositivi disinstalla il driver dell'Interface 1 e ricollega la camera. |
| Immagine scura | Nel companion attiva *Esposizione/guadagno auto* oppure alza *Gamma*. La PS3 Eye vuole luce: in una stanza buia anche 30 fps danno un'immagine migliore. |
| Frame persi a 75/187 fps | Usa una porta USB diretta, non un hub, e non condividere il controller con altri dispositivi molto attivi. |
| La camera non appare nell'app **Fotocamera** di Windows | È noto: quell'app vede solo le camere Media Foundation. Le app per videochiamate invece funzionano. |

---

## Linux

Il kernel ha già il driver video (`gspca_ov534`) e quello audio (`snd-usb-audio`). Su molte distribuzioni però:
- il microfono a 4 canali arriva con un profilo strano, molto basso e rumoroso, e senza un controllo di volume hardware;
- la sospensione automatica USB a volte fa sparire camera o microfono;
- i controlli della camera si perdono a ogni ricollegamento.

`linux/install.sh` risolve questi tre problemi.

### Requisiti
PipeWire (Fedora, Ubuntu 22.10 e successive, Arch, Debian 12 e successive), `pactl` (`pipewire-pulse`),
`v4l-utils`, Python 3 con `numpy`, `python3-tk` per il companion, `opencv` per l'anteprima del companion.

### Installazione
```sh
git clone https://github.com/Alexprox7/ps3eye-revival.git
cd ps3eye-revival
./linux/install.sh          # con la camera collegata; chiede sudo solo per la regola udev
```
Nelle app scegli il microfono **"PS3 Eye Microphone"**. Per renderlo predefinito: `pactl set-default-source ps3eye_mic`.
Il companion si avvia con `python3 companion.py`. Disinstallazione: `./linux/install.sh --uninstall`.

### Opzionale: 640×480 a 75 fps su Linux
Il driver del kernel arriva a 60 fps. Il driver di questo progetto funziona anche su Linux e arriva a 75 fps:
`pip install pyusb libusb-package numpy opencv-python-headless`, poi `python3 test_capture.py 640 75`. Stacca
temporaneamente il driver del kernel; per riaverlo basta ricollegare la camera.

---

## Come funziona

```
            Windows                                            Linux
PS3 Eye ──USB──┬─ Interface 0 (video) ── WinUSB              gspca_ov534 ── /dev/video* ──► app
               │      └─ ps3eye.py: libusb asincrono + RAW_IO, init OV534/OV7720,
               │         ricostruzione frame, debayer + curve (OpenCV)
               │      └─ ps3eye_service ──memoria condivisa──► softcam.dll (filtro DirectShow
               │                                               "PS3 Eye Camera") ──► Zoom/Teams/Chrome…
               └─ Interface 1 (audio) ── usbaudio.sys        snd-usb-audio ── PipeWire echo-cancel ──► "PS3 Eye Microphone"
```

Dettagli tecnici rilevanti:
- **RAW_IO**: senza questa opzione WinUSB inoltra una lettura alla volta, il buffer interno del chip OV534 si
  riempie e a 640×480 si perdono fino a 5 frame su 6. Con RAW_IO e 16 trasferimenti in coda non si perde nulla.
- Il sensore lavora in modalità RAW Bayer, quindi i suoi registri di luminosità e contrasto (0x9B/0x9C) non hanno
  effetto: misurato. Luminosità, contrasto e gamma sono applicati al computer con una tabella di conversione (LUT),
  prima della conversione dei colori.
- La camera virtuale accende la camera fisica solo quando un'app legge davvero i frame. Un'app che si limita a
  elencare le camere non accende il LED.

### Struttura
| File | Ruolo |
|---|---|
| `ps3eye.py` | driver in modalità utente (libusb), controlli del sensore, debayer |
| `ps3eye_service.py` | servizio in background che alimenta la webcam virtuale, applica le impostazioni dal vivo |
| `companion.py` | interfaccia grafica Tk (Windows e Linux) |
| `settings.py` | impostazioni persistenti (`%LOCALAPPDATA%\PS3Eye` oppure `~/.config/ps3eye`) |
| `vcam/` | fork di [softcam](https://github.com/tshino/softcam) (MIT) con nome, CLSID e memoria condivisa propri |
| `install.ps1`, `build.ps1` | installazione per utente e build della release Windows |
| `linux/` | configurazione PipeWire, regola udev, unit systemd |
| `test_capture.py` | autotest sull'hardware: fps reali, frame scartati, immagine di prova |

### Compilare da sorgente (Windows)
Requisiti: Visual Studio 2022 Build Tools (C++) e Python 3.10 o successivo.
```powershell
python -m pip install pyusb libusb-package numpy opencv-python-headless sounddevice pyinstaller
.\build.ps1                     # crea release\PS3Eye-windows.zip
python test_capture.py 640 75   # verifica sull'hardware
```
In alternativa, senza creare gli eseguibili: `.\install.ps1` dalla cartella dei sorgenti usa Python (`pythonw`) e la DLL compilata.

---

## Limiti noti e lavori futuri
- **Windows 11, app solo Media Foundation** (per esempio l'app Fotocamera): servirebbe una camera virtuale nativa
  (`MFCreateVirtualCamera`). Le app per videochiamate funzionano già con la camera DirectShow.
- **Microfono pulito su Windows**: riduzione del rumore o beamforming a livello di sistema richiedono un dispositivo
  audio virtuale, cioè un driver kernel firmato. Per ora ci si affida all'elaborazione delle app di videochiamata.
- Una sola PS3 Eye alla volta su Windows.
- La parte Linux non è ancora stata provata su hardware reale: segnala i problemi nelle issue.

## Licenza e crediti
GPL-2.0-or-later (vedi `LICENSE`). Le tabelle dei registri e il protocollo USB derivano dal driver Linux
`gspca/ov534` (Antonio Ospite, Jim Paris, Jean-François Moine, Richard Kaswy, Max Thrun), passando per
[PS3EYEDriver](https://github.com/inspirit/PS3EYEDriver) (Eugene Zatepyakin e altri).
`vcam/` è un fork di [softcam](https://github.com/tshino/softcam) © tshino, licenza MIT (`vcam/LICENSE`).
Usa [libusb](https://libusb.info) (LGPL-2.1), [Zadig/libwdi](https://github.com/pbatard/libwdi) e OpenCV.
