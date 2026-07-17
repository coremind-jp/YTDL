import subprocess
import json
import requests
import sys
import os
import io
import re
import time
import yt_dlp
from mutagen.id3 import ID3, TIT2, TPE1
from mutagen.mp3 import MP3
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

def finalize_audio_file(buffer, artist, title):
    # 1. バイナリを BytesIO に入れる
    file_like = io.BytesIO(buffer)

    if not artist or not title:
        print("Metadata missing. Skipping finalize.")
        return

    # 2. Mutagen で読み込み（MP3として明示）
    try:
        # file_like を直接渡して ID3 タグを操作
        audio = MP3(file_like)

        # ID3タグがない場合は作成
        if audio.tags is None:
            audio.add_tags()

        # タグの設定 (TIT2: Title, TPE1: Artist)
        audio.tags.add(TIT2(encoding=3, text=title))
        audio.tags.add(TPE1(encoding=3, text=artist))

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
                url
            ], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
        soruce, stderr_data = yt.communicate()
        if yt.returncode != 0:
            raise Exception(f"yt-dlp error: {stderr_data}")


        ffmpeg = subprocess.Popen( [
            'ffmpeg',
            '-i', 'pipe:0',
            '-f', 'mp3',
            '-ab', '320k',
            '-vn',
            '-loglevel', 'quiet',
            'pipe:1'
        ], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        mp3, stderr_data = ffmpeg.communicate(input=soruce)
        if ffmpeg.returncode != 0:
            raise Exception(f"ffmpeg error: {stderr_data}")


        print(f"Data size: {len(mp3)} bytes")
        print(f"Data head: {mp3[:10].hex()}")

        suggest_artist, suggest_title = get_acoustid_info(*get_audio_fingerprint(soruce))

        filename, tagged_mp3 = finalize_audio_file(
            mp3,
            suggest_artist or "Unknown Artist",
            suggest_title or "Unknown Title"
        )

        print(f"Finalized filename: {filename}, filesize: {len(mp3)} bytes")
        return filename, tagged_mp3
    except Exception as e:
        logging.getLogger().exception(f"Error during processing: {e}")
        return 'error', io.BytesIO()