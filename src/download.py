import subprocess
import json
import requests
import os
import io
import time
import logging

def get_audio_fingerprint(buffer):
    """fpcalc で音源指紋を生成 (JSON形式で出力)"""
    # -json オプションで duration と fingerprint を一度に取得
    cmd = ['fpcalc', '-json', '-']
    result = subprocess.run(
        cmd,
        input=io.BytesIO(buffer).getvalue(),
        capture_output=True,
    )

    if result.returncode != 0:
        print(f"fpcalc error: {result.stderr.strip()}")
        return 0, None

    response = json.loads(result.stdout.decode('utf-8'))
    print(f"fpcalc: {response['duration']}s, fingerprint length: {len(response['fingerprint'])}")

    return int(response['duration']), response['fingerprint']


def get_acoustid_info(duration, fingerprint):
    """AcoustID API に問い合わせ"""
    if not duration or not fingerprint:
        return None, None

    # AcoustID APIのレートリミット対策
    time.sleep(.4)
    # meta=recordings を指定すると MusicBrainz のメタデータが返ってくる
    response = requests.post('https://api.acoustid.org/v2/lookup', data={
        'format': 'json',
        'client': os.getenv("ACOUST_ID_API_KEY"),
        'meta': 'recordings',
        'duration': duration,
        'fingerprint': fingerprint
    })
    json = response.json()

    if json.get('status') != 'ok' or not json.get('results'):
        print(f"acoustid no matche: response {response.text}")
        return None, None

    results = [result for result in json['results'] if 'recordings' in result]
    if not results:
        print(f"acoustid no matche: recordings is empty.")
        return None, None

    print(f"suggestions: {len(results)}")
    for info in results:
        print(info)

    # 最もスコアの高い最初の結果を採用
    recording = results[0]['recordings'][0]
    artists = [a['name'] for a in recording.get('artists', [])]
    return ", ".join(artists) if artists else "Unknown Artist", recording.get('title')


def resolve_song_info_with_gemini(video_title: str):
    from google import genai
    print(f"Resolving song info with Gemini for title: {video_title}")

    with genai.Client() as client:
        response = client.models.generate_content(
            model='gemini-3.1-flash-lite',
            contents=(
                "以下の文字列から、アーティスト名と曲名を抽出し、『アーティスト名:::曲名』の形式で1行だけで答えてください。"
                "不明な場合は 'Unknown:::Unknown' としてください。\n"
                f"文字列: {video_title}"
            )
        )

        parts = response.text.strip().split(':::', 1)
        artist = parts[0].strip()
        title = parts[1].strip() if len(parts) > 1 else "Unknown"
        return artist, title

    return "Unknown", "Unknown"


def resolve_mime_type(image_data):
    if image_data.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    elif image_data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    elif image_data.startswith(b"GIF87a") or image_data.startswith(b"GIF89a"):
        return "image/gif"
    elif image_data.startswith(b"RIFF") and image_data[8:12] == b"WEBP":
        return "image/webp"
    return "image/jpeg"


def resolve_cover_art(artist: str, title: str):
    import urllib.parse

    try:
        json = requests.get('https://itunes.apple.com/search', params={
            'term': f'{artist} {title}',
            'media': 'music',
            'entity': 'song', # アルバム単体を探す場合は 'album' に変更
            'limit': 1,        # 最も関連性の高い1件を取得
        }).json()
    except Exception as e:
        print(f"Error fetching cover art: {e}")

    if json["resultCount"] > 0:
        print(f"Found cover art for {artist} - {title}: {json['results'][0]['artworkUrl100']}")
        cover_art = requests.get(json["results"][0]["artworkUrl100"].replace("100x100bb", "600x600bb"))

        if cover_art.status_code == 200: return cover_art.content
        else: print(f"Failed to fetch cover art image. Status code: {cover_art.status_code}")

        return json["results"][0]["artworkUrl100"].replace("100x100bb", "600x600bb")
    else:
        print("cover art not found.")

    return None


def finalize_audio_file(buffer, artist: str, title: str):
    from mutagen.id3 import ID3, TIT2, TPE1, APIC
    from mutagen.mp3 import MP3

    # 1. バイナリを BytesIO に入れる
    file_like = io.BytesIO(buffer)

    if not artist or not title:
        print("Metadata missing. Skipping finalize.")
        return "Unknown - Unknown", file_like

    # 2. Mutagen で読み込み（MP3として明示）
    try:
        # file_like を直接渡して ID3 タグを操作
        audio = MP3(file_like)

        # ID3タグがない場合は作成
        if audio.tags is None:
            audio.add_tags()

        # タグの設定 (TIT2: Title, TPE1: Artist)
        audio.tags.add(TPE1(encoding=3, text=artist))
        audio.tags.add(TIT2(encoding=3, text=title))

        covreer_art = resolve_cover_art(artist, title)
        if covreer_art:
            audio.tags.add(APIC(
                encoding=3,
                type=3,
                data=covreer_art,
                mime=resolve_mime_type(covreer_art),
                desc='Cover'))

        # 3. メモリ上のオブジェクトに保存
        audio.save(file_like)

    except Exception as e:
        print(f"Mutagen error: {e}")

    return f'{artist} - {title}', file_like


def exec(url, artist=None, title=None):
    print(f"Processing URL: {url}")

    try:
        yt = subprocess.Popen([
                'yt-dlp',
                '-f', 'bestaudio/best',
                '-o', '-',
                '--quiet',
                '--no-warnings',
                '--exec', 'before_dl:echo %(title)q',
                url
            ], stdout=subprocess.PIPE, stderr=subprocess.PIPE)

        yt_bytes, stderr = yt.communicate()
        if yt.returncode != 0:
            raise Exception(f"yt-dlp error: {stderr.decode('utf-8', errors='ignore')}")

        title_bytes, video_source = yt_bytes.split(b'\n', 1)
        # print(title_bytes.decode('utf-8', errors='ignore').strip())

        ffmpeg = subprocess.Popen( [
            'ffmpeg',
            '-i', 'pipe:0',
            '-f', 'mp3',
            '-ab', '320k',
            '-vn',
            '-loglevel', 'quiet',
            'pipe:1'
        ], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE)

        mp3, stderr = ffmpeg.communicate(input=video_source)
        if ffmpeg.returncode != 0:
            raise Exception(f"ffmpeg error: {stderr.decode('utf-8', errors='ignore')}")

        video_title = title_bytes.decode('utf-8', errors='ignore').strip()
        artist, title = resolve_song_info_with_gemini(video_title)
        if artist == "Unknown" or title == "Unknown":
            secondary_artist, secondary_title = get_acoustid_info(*get_audio_fingerprint(video_source))
            if artist == "Unknown" and secondary_artist:
                artist = secondary_artist
            if title == "Unknown" and secondary_title:
                title = secondary_title

        print(f"artist: {artist}, title: {title}, file size: {len(mp3)} bytes")
        filename, tagged_mp3 = finalize_audio_file(mp3, artist, title)

        return filename, tagged_mp3
    except Exception as e:
        logging.getLogger().exception(f"Error during processing: {e}")
        return 'error', io.BytesIO()
