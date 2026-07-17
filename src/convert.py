import os
from pydub import AudioSegment

# 1. M4Aファイルが入っているフォルダのパスを指定
input_dir = f'{os.getenv("RES_DIR")}/m4a'
output_dir = f'{os.getenv("RES_DIR")}/mp3'

# 保存先フォルダがなければ作成
if not os.path.exists(output_dir):
    os.makedirs(output_dir)

# フォルダ内のファイルをループ処理
for filename in os.listdir(input_dir):
    # .m4aファイルだけを対象にする
    if filename.lower().endswith(".m4a"):
        # フルパスを作成
        m4a_path = os.path.join(input_dir, filename)

        # 保存するファイル名を作成（拡張子を.mp3に変更）
        file_base = os.path.splitext(filename)[0]
        mp3_path = os.path.join(output_dir, f"{file_base}.mp3")

        print(f"変換中: {filename} ...")

        try:
            # 変換実行
            audio = AudioSegment.from_file(m4a_path, format="m4a")
            # bitrate="192k" などで音質指定も可能
            audio.export(mp3_path, format="mp3")
        except Exception as e:
            print(f"エラー発生 ({filename}): {e}")

print("\nすべての変換が完了しました！")