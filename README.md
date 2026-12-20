# 画像処理フローGUI

静止画向けのルールベース検査レシピを、コード編集なしで作成・試行・保存するWindows用GUIです。

## 起動

Python 3.10（動作確認: 3.10.11）で次を実行します。

```powershell
python -m pip install -r requirements.txt
python main.py
```

または `main.bat` をダブルクリックします。

パッケージとして開発用インストールする場合は、次でも起動できます。

```powershell
python -m pip install -e ".[editor]"
recipe-editor
```

## コード構成

コードは、実検査でも利用する共通コアと、レシピ作成専用GUIに分離しています。

```text
src/
├─ inspection_core/
│  ├─ processing/   # 共通、画像処理、マッチング、アルゴリズム、判定
│  ├─ recipe.py     # レシピモデル、検証、保存
│  ├─ model_folder.py # モデルフォルダと画像資産の保存・読み込み
│  └─ execution.py  # レシピ実行、画像読み込み
└─ recipe_editor/
   ├─ app.py        # アプリ状態とイベント制御
   ├─ app_layout.py # メニューと画面レイアウト
   ├─ choice_models.py   # 表示候補と内部IDの対応
   ├─ editor_session.py  # 編集状態とUndo/Redo
   ├─ image_browser.py   # 画像一覧と一時的な閲覧状態
   ├─ recipe_commands.py # レシピ変更操作
   └─ widgets.py    # 画像ビューと入力ダイアログ
```

`recipe_editor` は `inspection_core` に依存しますが、`inspection_core` はGUIに依存しません。
実検査アプリを追加する場合も `inspection_core` を直接利用します。

## テスト

標準ライブラリの `unittest` で全テストを実行できます。

```powershell
python -m unittest discover -s tests -p "test_*.py" -v
```

## 主な機能

- Threshold、領域選択・回転探索・位置姿勢差出力対応TemplateMatch、マッチ結果によるPositionCorrection、RightEdgeScan、安全な式によるOkNgJudge
- 不変ステップID、入力画像参照、有効切替、並替、複製、Undo/Redo
- 主出力と確認画像の分離、原画像/入力/出力/確認画像の切替
- フォルダ直下の画像一覧、自然順の前後移動・番号指定移動、画像切替時の任意の全実行
- フォルダ内全画像の一括実行と、選択した結果項目の`results.csv`出力
- ズーム、パン、画像座標・画素値表示、ドラッグによる検査窓入力
- model.json・テンプレート・サンプル画像をまとめたモデルフォルダ保存
- RightEdgeScanの検査窓を画像上のドラッグまたは座標入力で設定

判定式では `step_id.metric_key` の参照、四則演算、比較、`and` / `or`、`abs` / `min` / `max` が使えます。Pythonの任意コードは実行されません。

共通ROI機能は使用せず、処理範囲は各画像処理ステップのパラメータとして管理します。

一括実行では、右側の「結果」タブに現在選択中のステップの「出力・項目・値」をまとめて表示します。CSV出力はデフォルトOFFです。項目を選択し、「出力切替」ボタンまたはダブルクリックで`●／－`を切り替えます。この選択はモデルへ保存され、Undo/Redoの対象にもなります。`results.csv`は`main.py`と同じフォルダへ上書き保存され、画像読込・処理エラーが発生した画像も記録して残りの画像を続行します。

## モデルフォルダ

GUIではモデルを次のフォルダ単位で保存・読み込みします。JSON内の画像パスはモデルフォルダからの相対パスになるため、フォルダ全体を移動できます。

```text
モデル名/
├─ model.json
├─ templates/   # TemplateMatchで使用する画像
└─ sample/      # 編集時のサンプル画像
```
