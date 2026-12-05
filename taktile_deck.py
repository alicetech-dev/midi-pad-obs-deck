#!/usr/bin/env python3
"""Taktile Deck: los pads de un teclado MIDI (probado con el Korg Taktile) como Stream Deck de OBS.

Es dueño del puerto del teclado:
  teclado (rawmidi) -> este programa -> VirMIDI (FluidSynth, REAPER, Hydrogen...)
- Las teclas pasan tal cual.
- Los pads (notas de config "pads") se pasan al canal 10 = batería y, además,
  disparan su acción de OBS según el modo (archivo ~/.config/taktile_deck/modo):
    bateria -> suena la batería + solo las acciones marcadas "tambien_en_bateria"
    deck    -> no suena nada, cada pad dispara su acción (escena, sonido, animación)
"""
import asyncio, base64, hashlib, json, os, sys, time

HERE = os.path.dirname(os.path.abspath(__file__))
CFG_DIR = os.path.expanduser(os.environ.get("TAKTILE_DECK_DIR", "~/.config/taktile_deck"))
CFG = json.load(open(os.path.join(CFG_DIR, "config.json")))
OBS = json.load(open(os.path.join(CFG_DIR, "obs.json")))  # {"url":..., "password":...}
MODO_F = os.path.join(CFG_DIR, "modo")
PADS = {int(k): v for k, v in CFG["pads"].items()}
CANAL_PADS = CFG["canal_pads"] - 1          # 0-based
CANAL_BATERIA = 9


def log(*a):
    print(time.strftime("%H:%M:%S"), *a, flush=True)


_modo = ("bateria", 0.0)
def modo():
    global _modo
    try:
        m = os.stat(MODO_F).st_mtime
        if m != _modo[1]:
            _modo = (open(MODO_F).read().strip() or "bateria", m)
            log("modo:", _modo[0])
    except FileNotFoundError:
        pass
    return _modo[0]


# ---------------- OBS WebSocket v5 ----------------
class Obs:
    def __init__(self):
        self.ws = None; self.n = 0; self.pend = {}; self.lock = asyncio.Lock()

    async def run(self):
        import websockets
        while True:
            try:
                async with websockets.connect(OBS["url"], max_size=None) as ws:
                    hello = json.loads(await ws.recv())["d"]
                    ident = {"rpcVersion": 1, "eventSubscriptions": 0}
                    a = hello.get("authentication")
                    if a:
                        s = base64.b64encode(hashlib.sha256((OBS["password"] + a["salt"]).encode()).digest()).decode()
                        ident["authentication"] = base64.b64encode(hashlib.sha256((s + a["challenge"]).encode()).digest()).decode()
                    await ws.send(json.dumps({"op": 1, "d": ident}))
                    if json.loads(await ws.recv())["op"] != 2:
                        raise RuntimeError("OBS rechazó la identificación")
                    self.ws = ws; log("OBS conectado")
                    async for raw in ws:
                        m = json.loads(raw)
                        if m["op"] == 7:
                            f = self.pend.pop(m["d"]["requestId"], None)
                            if f and not f.done(): f.set_result(m["d"])
            except Exception as e:
                log("OBS desconectado:", e)
            self.ws = None
            for f in self.pend.values():
                if not f.done(): f.set_exception(ConnectionError("OBS"))
            self.pend.clear()
            await asyncio.sleep(3)

    async def req(self, tipo, **data):
        if not self.ws: raise ConnectionError("OBS no conectado")
        self.n += 1; rid = str(self.n)
        f = asyncio.get_running_loop().create_future(); self.pend[rid] = f
        await self.ws.send(json.dumps({"op": 6, "d": {"requestType": tipo, "requestId": rid, "requestData": data}}))
        r = await asyncio.wait_for(f, 5)
        return r["requestStatus"]["result"], r.get("responseData", {})

    async def item_en_escena(self, escena, fuente, kind, settings, monitor=False):
        """Devuelve el sceneItemId de la fuente en la escena; la crea/agrega si falta."""
        ok, d = await self.req("GetSceneItemId", sceneName=escena, sourceName=fuente)
        if ok: return d["sceneItemId"]
        ok, d = await self.req("CreateInput", sceneName=escena, inputName=fuente, inputKind=kind, inputSettings=settings)
        if ok:
            if monitor:
                await self.req("SetInputAudioMonitorType", inputName=fuente, monitorType="OBS_MONITORING_TYPE_MONITOR_AND_OUTPUT")
            return d["sceneItemId"]
        ok, d = await self.req("CreateSceneItem", sceneName=escena, sourceName=fuente)
        return d.get("sceneItemId") if ok else None


obs = Obs()
_ocultar = {}

def ruta(f):
    """Rutas relativas (sfx/x.wav, anim/x.html) se resuelven desde la carpeta del programa."""
    return f if os.path.isabs(f) else os.path.join(HERE, f)


async def accion(a):
    try:
        t = a["tipo"]
        if "archivo" in a:
            a = {**a, "archivo": ruta(os.path.expanduser(a["archivo"]))}
        if t == "escena":
            await obs.req("SetCurrentProgramScene", sceneName=a["escena"])
        elif t == "sonido":
            esc = (await obs.req("GetCurrentProgramScene"))[1]["currentProgramSceneName"]
            nombre = "DECK " + os.path.splitext(os.path.basename(a["archivo"]))[0]
            await obs.item_en_escena(esc, nombre, "ffmpeg_source",
                                     {"local_file": a["archivo"], "is_local_file": True, "restart_on_activate": False,
                                      "close_when_inactive": False}, monitor=True)
            await obs.req("TriggerMediaInputAction", inputName=nombre, mediaAction="OBS_WEBSOCKET_MEDIA_INPUT_ACTION_RESTART")
        elif t == "animacion":
            esc = (await obs.req("GetCurrentProgramScene"))[1]["currentProgramSceneName"]
            v = (await obs.req("GetVideoSettings"))[1]
            nombre = "DECK " + os.path.splitext(os.path.basename(a["archivo"]))[0]
            iid = await obs.item_en_escena(esc, nombre, "browser_source",
                                           {"is_local_file": True, "local_file": a["archivo"], "width": v["baseWidth"],
                                            "height": v["baseHeight"], "restart_when_active": True, "shutdown": True})
            n = len((await obs.req("GetSceneItemList", sceneName=esc))[1]["sceneItems"])
            await obs.req("SetSceneItemIndex", sceneName=esc, sceneItemId=iid, sceneItemIndex=n - 1)
            await obs.req("SetSceneItemEnabled", sceneName=esc, sceneItemId=iid, sceneItemEnabled=False)
            await asyncio.sleep(0.05)
            await obs.req("SetSceneItemEnabled", sceneName=esc, sceneItemId=iid, sceneItemEnabled=True)
            clave = (esc, iid)
            if clave in _ocultar: _ocultar[clave].cancel()
            async def ocultar():
                await asyncio.sleep(a.get("segundos", 4))
                await obs.req("SetSceneItemEnabled", sceneName=esc, sceneItemId=iid, sceneItemEnabled=False)
            _ocultar[clave] = asyncio.create_task(ocultar())
        log("acción", t, a.get("escena") or os.path.basename(a.get("archivo", "")))
    except Exception as e:
        log("acción falló:", a, e)


# ---------------- MIDI (rawmidi) ----------------
def largo(st):
    if st < 0xF0: return 3 if (st & 0xF0) not in (0xC0, 0xD0) else 2
    return {0xF1: 2, 0xF2: 3, 0xF3: 2}.get(st, 1)


def tarjeta(nombre):
    """'taktile' -> /dev/snd/midiC1D0 buscando el nombre en /proc/asound/cards."""
    for linea in open("/proc/asound/cards"):
        partes = linea.split()
        if partes and partes[0].isdigit() and nombre.lower() in linea.lower():
            return f"/dev/snd/midiC{partes[0]}D0"
    raise OSError(f"no encuentro la tarjeta '{nombre}'")


async def midi():
    loop = asyncio.get_running_loop()
    while True:
        try:
            ent, sal = tarjeta(CFG["entrada"]), tarjeta(CFG["salida"])
            fin = os.open(ent, os.O_RDONLY | os.O_NONBLOCK)
            fout = os.open(sal, os.O_WRONLY)
        except OSError as e:
            log("no puedo abrir MIDI:", e); await asyncio.sleep(3); continue
        log("MIDI abierto", ent, "->", sal)
        q = asyncio.Queue()
        def leer():
            try: q.put_nowait(os.read(fin, 512))
            except BlockingIOError: pass
            except OSError: q.put_nowait(b"")
        loop.add_reader(fin, leer)
        run = None; buf = []; sysex = False
        try:
            while True:
                data = await q.get()
                if not data: raise OSError("Taktile desconectado")
                for b in data:
                    if b >= 0xF8: os.write(fout, bytes([b])); continue          # tiempo real
                    if sysex:
                        buf.append(b)
                        if b == 0xF7: os.write(fout, bytes(buf)); sysex = False
                        continue
                    if b == 0xF0: sysex = True; buf = [b]; continue
                    if b & 0x80: run = b; buf = [b]
                    elif run is None: continue
                    elif not buf: buf = [run]
                    if b & 0x80: pass
                    else: buf.append(b)
                    if len(buf) < largo(buf[0]): continue
                    msg, buf = buf, []
                    if run >= 0xF0: run = None
                    tipo, can = msg[0] & 0xF0, msg[0] & 0x0F
                    if tipo in (0x80, 0x90) and can == CANAL_PADS and msg[1] in PADS:
                        pad = PADS[msg[1]]; m = modo()
                        on = tipo == 0x90 and msg[2] > 0
                        if m != "deck":
                            os.write(fout, bytes([tipo | CANAL_BATERIA, msg[1], msg[2]]))
                        if on and pad.get("accion") and (m == "deck" or pad.get("tambien_en_bateria")):
                            asyncio.create_task(accion(pad["accion"]))
                        continue
                    os.write(fout, bytes(msg))
        except OSError as e:
            log("MIDI:", e)
        finally:
            loop.remove_reader(fin); os.close(fin); os.close(fout)
        await asyncio.sleep(2)


async def main():
    modo()
    await asyncio.gather(obs.run(), midi())

if __name__ == "__main__":
    asyncio.run(main())
