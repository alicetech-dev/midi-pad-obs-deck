<img src=".github/brand/header.svg" width="100%" alt="MIDI Pad OBS Deck · a Blackrose Corporation product" />

# MIDI Pad OBS Deck

Turns the **drum pads of a MIDI keyboard** (built for the Korg Taktile) into a **Stream Deck for OBS**, without losing them
as an instrument. The program owns the keyboard's raw MIDI port, so it works at the level of the Linux kernel (rawmidi)
instead of ALSA sequencer connections. It forwards everything to a virtual MIDI port (`snd-virmidi`) for FluidSynth, REAPER,
Hydrogen or any synth.

- **Keys** pass through untouched. **Pads** are remapped to channel 10 (drums) and can also trigger an OBS action.
- **Two modes** (`bin/taktile-deck-modo bateria|deck`, applied live):
  - `bateria`: the pads sound as drums, plus the actions marked `tambien_en_bateria` (e.g. the cymbal throws hearts on stream).
  - `deck`: silent, and each pad is a button.
- **Actions** use the **OBS WebSocket v5** protocol (implemented directly, with authentication and auto-reconnect):
  - switch scenes;
  - play a sound (creates the media source if missing and restarts it);
  - show a browser-source animation on top for N seconds (included: a pixel-art hearts rain).
- It is a small MIDI parser: running status, SysEx and real-time messages pass through intact. It also recovers when the
  keyboard is unplugged.
- `gen_sfx.py` synthesizes the included chiptune effects (coin, power-up, fanfare) from square waves.

```bash
sudo modprobe snd-virmidi
mkdir -p ~/.config/taktile_deck
cp config.example.json ~/.config/taktile_deck/config.json   # map pad notes to actions
cp obs.example.json ~/.config/taktile_deck/obs.json         # OBS WebSocket URL and password
pip install websockets && python3 taktile_deck.py           # or install taktile-deck.service (systemd --user)
```
`bin/liberar-taktile` frees the keyboard's port before starting. `bin/taktile-autoconnect` keeps VirMIDI connected to
FluidSynth. Code comments are in Spanish.

---
<div align="center">

<img src=".github/brand/logo.svg" width="380" alt="Blackrose Corporation" />

**A Blackrose Corporation product** · founded and led by **Blackrose**, founder &amp; CEO · [github.com/alicetech-dev](https://github.com/alicetech-dev)<br>
<sub>Un producto de Blackrose Corporation · fundada y dirigida por Blackrose, fundadora y CEO</sub>

</div>
