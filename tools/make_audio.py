"""สร้างไฟล์เสียงอ่าน audio/<id>.mp3 ของทุกหน้า ด้วยเสียง Microsoft Premwadee Neural (ผู้หญิง)

ใช้เมื่อแก้เนื้อเรื่องใน index.html แล้วอยากได้เสียงใหม่:
    pip install edge-tts imageio-ffmpeg
    python tools/make_audio.py            # ทุกหน้า
    python tools/make_audio.py laplae     # เฉพาะบางหน้า

ข้อความที่อ่านมาจาก PAGES ใน index.html: ใช้ narration ถ้ามี (ตัวเลข = เว้นจังหวะเป็นมิลลิวินาที)
ไม่มีจึงอ่านชื่อเรื่องและเนื้อเรื่องทีละย่อหน้า ต้องต่ออินเทอร์เน็ต และต้องมี Microsoft Edge ในเครื่อง
"""
import asyncio, hashlib, json, os, re, subprocess, sys, tempfile, html

import edge_tts
import imageio_ffmpeg

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
VOICE = 'th-TH-PremwadeeNeural'
DEFAULT_RATE = -5
RATES = {'laplae': -12}  # เรื่องเล่า/ตำนาน อ่านช้าลงแบบเล่านิทาน

# ใช้ JS ใน Edge แปลง PAGES เป็นรายการวรรค (ตรรกะเดียวกับเสียงอ่านสำรองในหน้าเว็บ)
EXTRACT_JS = r"""
const clean = s => String(s).replace(/["“”'‘’]/g, '').replace(/Dong Lakhon/gi, 'ดงละคร').replace(/\s+/g, ' ').trim();
const out = {};
for (const [id, p] of Object.entries(PAGES)) {
  if (p.narration) { out[id] = p.narration.map(x => typeof x === 'number' ? x : clean(x)); continue; }
  const segs = [clean(p.title), 700];
  p.story.forEach((para, i) => { segs.push(clean(para)); if (i < p.story.length - 1) segs.push(600); });
  out[id] = segs;
}
document.getElementById('out').textContent = JSON.stringify(out);
"""


def find_edge():
    for base in (os.environ.get('ProgramFiles(x86)'), os.environ.get('ProgramFiles')):
        if base:
            p = os.path.join(base, 'Microsoft', 'Edge', 'Application', 'msedge.exe')
            if os.path.exists(p):
                return p
    sys.exit('ไม่พบ Microsoft Edge')


def load_segments(tmp):
    src = open(os.path.join(ROOT, 'index.html'), encoding='utf-8').read()
    m = re.search(r'const PAGES = \{.*?\n\};', src, re.S)
    if not m:
        sys.exit('ไม่พบ PAGES ใน index.html')
    page = os.path.join(tmp, 'extract.html')
    with open(page, 'w', encoding='utf-8') as f:
        f.write('<!DOCTYPE html><meta charset="utf-8"><pre id="out"></pre><script>'
                + m.group(0) + EXTRACT_JS + '</script>')
    dom = subprocess.run([find_edge(), '--headless=new', '--disable-gpu', '--virtual-time-budget=2000',
                          '--dump-dom', 'file:///' + page.replace('\\', '/')],
                         capture_output=True, text=True, encoding='utf-8').stdout
    pre = re.search(r'<pre id="out">(.*?)</pre>', dom, re.S)
    if not pre or not pre.group(1).strip():
        sys.exit('อ่าน PAGES ไม่สำเร็จ')
    return json.loads(html.unescape(pre.group(1)))


CACHE = os.path.join(ROOT, 'tools', '.tts-cache')  # เก็บวรรคที่สร้างแล้ว รันซ้ำไม่ต้องขอใหม่
# บริการปฏิเสธบางคู่ "ข้อความ + ความเร็ว + ระดับเสียง" แบบตายตัว จึงขยับทีละนิด (หูแยกไม่ออก)
VARIANTS = [(r, p) for p in (0, -2, 2, -4, 4) for r in (0, 1, -1, 2, -2, 3, -3)]


async def tts_once(text, rate, out):
    for i, (dr, dp) in enumerate(VARIANTS):
        try:
            await edge_tts.Communicate(text, VOICE, rate=f'{rate + dr:+d}%', pitch=f'{dp:+d}Hz').save(out)
            if os.path.getsize(out) > 0:
                return True
        except Exception:
            pass
        await asyncio.sleep(0.5)
    return False


async def synth(text, rate):
    os.makedirs(CACHE, exist_ok=True)
    key = hashlib.sha1(f'{VOICE}|{rate}|{text}'.encode()).hexdigest()[:16]
    out = os.path.join(CACHE, key + '.mp3')
    if os.path.exists(out) and os.path.getsize(out) > 0:
        return out
    if await tts_once(text, rate, out):
        return out
    # ยังไม่ผ่าน: แบ่งครึ่งตามช่องว่างแล้วสร้างทีละส่วน
    words = text.split(' ')
    if len(words) < 2:
        sys.exit(f'สร้างเสียงไม่ได้: {text}')
    print(f'  แบ่งวรรค: {text[:30]}...', flush=True)
    mid = len(words) // 2
    parts = [await synth(' '.join(words[:mid]), rate), await synth(' '.join(words[mid:]), rate)]
    with open(out, 'wb') as f:  # MP3 รูปแบบเดียวกันต่อกันตรง ๆ ได้
        for q in parts:
            f.write(open(q, 'rb').read())
    return out


async def build(pid, segs, tmp, ffmpeg):
    rate = RATES.get(pid, DEFAULT_RATE)
    args, labels = [ffmpeg, '-y', '-loglevel', 'error'], []
    n = 0
    for s in segs:
        if isinstance(s, (int, float)):
            args += ['-f', 'lavfi', '-t', f'{s / 1000:.3f}', '-i', 'anullsrc=r=24000:cl=mono']
        else:
            part = await synth(s, rate)
            args += ['-i', part]
        labels.append(f'[{n}:a]')
        n += 1
    out = os.path.join(ROOT, 'audio', pid + '.mp3')
    args += ['-filter_complex', ''.join(labels) + f'concat=n={n}:v=0:a=1[a]', '-map', '[a]',
             '-ar', '24000', '-ac', '1', '-b:a', '64k', out]
    subprocess.run(args, check=True)
    print('ok', pid, os.path.getsize(out) // 1024, 'KB')


async def main():
    os.makedirs(os.path.join(ROOT, 'audio'), exist_ok=True)
    ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()
    with tempfile.TemporaryDirectory() as tmp:
        pages = load_segments(tmp)
        want = sys.argv[1:] or list(pages)
        for pid in want:
            await build(pid, pages[pid], tmp, ffmpeg)


if __name__ == '__main__':
    asyncio.run(main())
