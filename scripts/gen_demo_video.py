"""Generate system demo video from PPTX slides using Pillow + say + ffmpeg."""

import os, sys, subprocess, json, time, math, asyncio
from PIL import Image, ImageDraw, ImageFont
from pptx import Presentation
import xml.etree.ElementTree as ET
import edge_tts

# Config
PPTX_PATH = "docs/superpowers/specs/Knowledge-Agent-Platform-售前方案.pptx"
OUTPUT_DIR = "/tmp/demo_video4"
OUTPUT_VIDEO = "docs/superpowers/Knowledge-Agent-Platform-演示视频.mp4"
FFMPEG = "/Library/Frameworks/Python.framework/Versions/3.13/lib/python3.13/site-packages/imageio_ffmpeg/binaries/ffmpeg-macos-x86_64-v7.1"

# Dimensions
W, H = 1920, 1080
FPS = 1  # 1 second per slide for image display

# Colors (matching PPTX dark theme)
BG = (26, 26, 46)
TITLE_COLOR = (255, 255, 255)
TEXT_COLOR = (220, 220, 240)
ACCENT = (0, 150, 214)
LIGHT_GRAY = (160, 160, 176)
SECTION_BG = (22, 22, 40)
DARK_CARD = (37, 37, 69)

def get_slide_texts(pptx_path):
    """Extract structured text content from each slide."""
    prs = Presentation(pptx_path)
    slides_data = []
    for slide in prs.slides:
        texts = []
        for shape in slide.shapes:
            if shape.has_text_frame:
                for para in shape.text_frame.paragraphs:
                    t = para.text.strip()
                    if t:
                        texts.append(t)
        slides_data.append(texts)
    return slides_data

def wrap_text(text, font, max_width, draw):
    """Wrap text to fit within max_width."""
    words = text.split()
    if not words:
        return [""]
    lines = []
    current = ""
    for word in words:
        test = current + " " + word if current else word
        bbox = draw.textbbox((0, 0), test, font=font)
        if bbox[2] - bbox[0] <= max_width:
            current = test
        else:
            if current:
                lines.append(current)
            current = word
    if current:
        lines.append(current)
    return lines if lines else [""]

def wrap_text_chinese(text, font, max_width, draw):
    """Wrap Chinese text character by character to fit max_width."""
    lines = []
    current = ""
    for char in text:
        test = current + char
        bbox = draw.textbbox((0, 0), test, font=font)
        if bbox[2] - bbox[0] <= max_width:
            current = test
        else:
            if current:
                lines.append(current)
            current = char
    if current:
        lines.append(current)
    return lines if lines else [""]

def create_slide_image(texts, slide_num, total_slides, output_dir):
    """Create a video frame image for a slide."""
    img = Image.new("RGB", (W, H), BG)
    draw = ImageDraw.Draw(img)

    # Try to load fonts
    font_large = None
    font_medium = None
    font_small = None

    for size_large, size_med, size_small in [(48, 28, 22), (42, 24, 20), (36, 22, 18)]:
        for font_path in [
            "/System/Library/Fonts/PingFang.ttc",
            "/System/Library/Fonts/STHeiti Light.ttc",
            "/System/Library/Fonts/Helvetica.ttc",
        ]:
            try:
                font_large = ImageFont.truetype(font_path, size_large, encoding="unic")
                font_medium = ImageFont.truetype(font_path, size_med, encoding="unic")
                font_small = ImageFont.truetype(font_path, size_small, encoding="unic")
                break
            except:
                continue
        if font_large:
            break

    if not font_large:
        font_large = ImageFont.load_default()
        font_medium = font_large
        font_small = font_large

    # Determine title: the first prominent text that looks like a title
    title = ""
    body_texts = []

    # Skip decorative texts that are too short or are page numbers
    for t in texts:
        if not title:
            # First non-empty meaningful text is the title
            if len(t) > 2 and not t.startswith("•") and not t.startswith("✓"):
                title = t
            continue

    # Collect body texts (skip title and very short items)
    body_started = False
    for t in texts:
        if t == title and not body_started:
            body_started = True
            continue
        if len(t) > 1 and t != title:
            body_texts.append(t)

    # Draw top bar
    draw.rectangle([(0, 0), (W, 90)], fill=SECTION_BG)

    # Draw page number
    pn_text = f"{slide_num + 1} / {total_slides}"
    draw.text((W - 120, 32), pn_text, font=font_small, fill=LIGHT_GRAY)

    # Draw title
    title_y = 18
    draw.text((60, title_y), title, font=font_large, fill=TITLE_COLOR)

    # Draw accent line under title
    draw.rectangle([(60, 85), (260, 90)], fill=ACCENT)

    # Draw body content
    body_y = 130
    indent = 60

    # Process body texts for display
    content_lines = []
    for t in body_texts:
        # Skip already used texts
        if t in content_lines:
            continue

        # Clean up the text
        clean = t.replace("", " ")

        # Check if it looks like a section header or bullet
        is_bullet = clean.startswith("•") or clean.startswith("✓") or clean.startswith("✅")
        is_header = clean.startswith("📂") or clean.startswith("🔐") or clean.startswith("👥") or \
                    clean.startswith("🏢") or clean.startswith("☁️") or clean.startswith("🔄") or \
                    clean.startswith("📋") or clean.startswith("⚙") or clean.startswith("🎯") or \
                    clean.startswith("🏠") or clean.startswith("💰") or clean.startswith("👑") or \
                    clean.startswith("🔑") or clean.startswith("📨") or clean.startswith("🔒") or \
                    clean.startswith("📱") or clean.startswith("💬") or clean.startswith("📐") or \
                    clean.startswith("👥") or clean.startswith("🏭") or clean.startswith("🔧") or \
                    clean.startswith("📝") or clean.startswith("VS") or clean.startswith("⏱") or \
                    clean.startswith("📚") or clean.startswith("👨") or clean.startswith("🔍") or \
                    clean.startswith("⏱") or clean.startswith("📄") or clean.startswith("🔐") or \
                    clean.startswith("🔄") or clean.startswith("01") or clean.startswith("02") or \
                    clean.startswith("03") or clean.startswith("04") or clean.startswith("05")

        # Get font size based on content type
        if is_header or is_bullet:
            font = font_medium
            color = TEXT_COLOR
        elif len(clean) < 15:
            font = font_medium
            color = TITLE_COLOR
        else:
            font = font_small
            color = LIGHT_GRAY

        # Wrap text
        max_width = W - 120
        if is_header:
            wrapped = [clean]
        else:
            wrapped = wrap_text_chinese(clean + " ", font, max_width, draw)

        for line in wrapped:
            draw.text((indent, body_y), line, font=font, fill=color)
            body_y += font.size + 6

        body_y += 4

    # Save
    os.makedirs(output_dir, exist_ok=True)
    path = os.path.join(output_dir, f"slide_{slide_num:03d}.png")
    img.save(path)
    return path

def generate_audio(texts, slide_num, output_dir, lang="zh"):
    """Generate TTS audio for slide narration using edge-tts (neural voices)."""
    audio_path = os.path.join(output_dir, f"audio_{slide_num:03d}.mp3")

    # Read speaker notes from PPTX if available
    narration = ""
    try:
        prs = Presentation(PPTX_PATH)
        if slide_num < len(prs.slides):
            slide = prs.slides[slide_num]
            if slide.has_notes_slide:
                notes = slide.notes_slide.notes_text_frame.text
                if notes and len(notes) > 10:
                    notes = notes.replace("【", "").replace("】", "").replace("**", "")
                    parts = [p.strip() for p in notes.split("\n") if p.strip()]
                    if parts:
                        narration = " ".join(parts[:5])
    except:
        pass

    if not narration or len(narration) < 20:
        title = texts[0] if texts else ""
        body = []
        for t in texts[1:]:
            if len(t) > 5 and not any(skip in t for skip in ["---", "===", "```"]):
                body.append(t)
            if len(body) >= 3:
                break
        narration = f"{title}. {' '.join(body)}"

    # Clean up text for TTS
    narration = narration.replace("—", "").replace("……", "...").replace("●", "").replace("•", ",")
    narration = narration.replace("✓", "").replace("✅", "").replace("→", "")

    # Use edge-tts with neural voice
    try:
        # Use XiaoxiaoNeural - the best Chinese neural voice
        voice = "zh-CN-YunyangNeural"
        tts = edge_tts.Communicate(narration, voice=voice)
        asyncio.run(tts.save(audio_path))
        if os.path.isfile(audio_path) and os.path.getsize(audio_path) > 1000:
            return audio_path
    except Exception as e:
        print(f"    edge-tts error: {e}")

    return None

def get_audio_duration(audio_path):
    """Get audio duration using ffmpeg directly."""
    # Use ffmpeg to get mp3 duration accurately
    cmd = [FFMPEG, "-i", audio_path, "-f", "null", "-"]
    try:
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=30)
        # Parse ffmpeg output for duration
        for line in result.stderr.split("\n"):
            if "Duration" in line:
                parts = line.strip().split(",")[0]
                dur_str = parts.split("Duration:")[1].strip()
                h, m, s = dur_str.split(":")
                return float(h) * 3600 + float(m) * 60 + float(s)
        return 5.0
    except:
        return 5.0

def create_video():
    """Main video creation function."""
    print("=" * 60)
    print("Knowledge Agent 平台演示视频生成")
    print("=" * 60)

    # Step 1: Extract slide content
    print("\n[1/5] 读取 PPTX 内容...")
    slides_data = get_slide_texts(PPTX_PATH)
    total = len(slides_data)
    print(f"  共 {total} 页")

    # Step 2: Generate slide images
    print("\n[2/5] 生成幻灯片图像...")
    image_paths = []
    for i, texts in enumerate(slides_data):
        path = create_slide_image(texts, i, total, OUTPUT_DIR)
        image_paths.append(path)
        print(f"  ✓ 第 {i+1}/{total} 页")

    # Step 3: Generate TTS audio
    print("\n[3/5] 生成语音旁白（使用 macOS TTS）...")
    audio_paths = []
    for i, texts in enumerate(slides_data):
        audio = generate_audio(texts, i, OUTPUT_DIR)
        audio_paths.append(audio)
        if audio:
            dur = get_audio_duration(audio)
            print(f"  ✓ 第 {i+1}/{total} 页 ({dur:.1f}s)")
        else:
            print(f"  ✗ 第 {i+1}/{total} 页 (音频生成失败)")

    # Step 4: Create concat file for ffmpeg
    print("\n[4/5] 合成视频...")

    # First, let's just do a simple version: each image displays for its audio duration
    # with crossfade transitions

    # Create a simple version: each image shows for the duration of its audio + 1s buffer
    image_list = os.path.join(OUTPUT_DIR, "images.txt")
    filter_complex_parts = []
    input_index = 0
    total_duration = 0

    with open(image_list, "w") as f:
        for i, (img_path, audio_path) in enumerate(zip(image_paths, audio_paths)):
            if audio_path and os.path.isfile(audio_path):
                duration = get_audio_duration(audio_path) + 1.0
            else:
                duration = 5.0  # Default 5 seconds
            total_duration += duration
            f.write(f"file '{img_path}'\n")
            f.write(f"duration {duration:.2f}\n")
        f.write(f"file '{image_paths[-1]}'\n")  # Last frame needs to be specified again

    # Build audio concat list
    audio_list = os.path.join(OUTPUT_DIR, "audio_list.txt")
    valid_audios = []
    for ap in audio_paths:
        if ap and os.path.isfile(ap):
            valid_audios.append(ap)

    if valid_audios:
        with open(audio_list, "w") as f:
            for ap in valid_audios:
                f.write(f"file '{ap}'\n")

        # Use ffmpeg to concat images and audio
        video_no_audio = os.path.join(OUTPUT_DIR, "video_temp.mp4")

        # Step 1: Create video from images with proper durations
        cmd1 = [FFMPEG, "-y", "-f", "concat", "-safe", "0",
                "-i", image_list,
                "-c:v", "libx264", "-pix_fmt", "yuv420p",
                "-r", str(FPS),
                video_no_audio]
        print(f"  Running: ffmpeg -f concat -i images.txt ...")
        subprocess.run(cmd1, capture_output=True)

        # Step 2: Concat all audio files
        audio_concat = os.path.join(OUTPUT_DIR, "audio_concat.aiff")
        cmd2 = [FFMPEG, "-y", "-f", "concat", "-safe", "0",
                "-i", audio_list,
                "-acodec", "copy",
                audio_concat]
        subprocess.run(cmd2, capture_output=True)

        # Step 3: Combine video and audio
        cmd3 = [FFMPEG, "-y",
                "-i", video_no_audio,
                "-i", audio_concat,
                "-c:v", "libx264", "-c:a", "aac",
                "-pix_fmt", "yuv420p",
                "-shortest",
                OUTPUT_VIDEO]
        print(f"  合成最终视频...")
        result = subprocess.run(cmd3, capture_output=True, text=True)

        if os.path.isfile(OUTPUT_VIDEO):
            size_mb = os.path.getsize(OUTPUT_VIDEO) / (1024 * 1024)
            print(f"\n{'=' * 60}")
            print(f"✅ 视频生成完成!")
            print(f"  路径: {OUTPUT_VIDEO}")
            print(f"  大小: {size_mb:.1f} MB")
            print(f"  时长: {total_duration:.0f} 秒")
            print(f"  分辨率: {W}x{H}")
            print(f"{'=' * 60}")
        else:
            print(f"❌ 视频合成失败")
            print(result.stderr[:500])
    else:
        print("❌ 没有有效的音频文件")
        return

if __name__ == "__main__":
    create_video()
