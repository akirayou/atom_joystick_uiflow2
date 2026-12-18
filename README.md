# Atom JoyStick + UIFlow2 ESP-NOW

M5Stack Atom JoyStickから、M5Stack Core2のUIFlow2プログラムへスティックとボタンの状態を送ります。ESP-NOWのブロードキャストを使い、Wi-Fiルーターや相手のMACアドレス登録なしで通信します。

## ファイル

| ファイル | 用途 |
| --- | --- |
| `atom_joystick_sender.py` | Atom JoyStick側の送信プログラム |
| `atom_joystick_core2.m5b2` | Core2側で利用するUIFlow2カスタムブロック |
| `core2_joystick_visualizer.m5f2` | Core2で受信データを表示するサンプルプロジェクト |

## 用意するもの

- Atom JoyStick v1.1（AtomS3R搭載）またはAtom JoyStick（AtomS3搭載）
- M5Stack Core2
- M5Burner、UIFlow2、データ通信できるUSBケーブル

AtomS3R搭載のJoyStick v1.1とCore2で基本的な通信を確認しています。チャネル照合を追加した最新版の実機間通信と、AtomS3搭載モデルでの動作は未確認です。

## 1. Atom JoyStickに送信プログラムを入れる

1. M5Burnerで、搭載モジュールに合ったUIFlow2ファームウェアを書き込みます。v1.1は **AtomS3R**、従来モデルは **AtomS3** を選びます。
2. [UIFlow2](https://uiflow2.m5stack.com/) を開き、AtomをUSBで接続します。
3. WebTerminalのファイル管理機能から `atom_joystick_sender.py` をAtomに転送し、`/flash/main.py` として保存します。既存の `main.py` が必要なら、先にバックアップしてください。
4. M5Burnerの起動設定を **Run main.py directly** にし、再起動します。設定の変更はM5BurnerのConfigureで行えます。

Atom JoyStick v1.1の電池を充電するときは、台座側のUSB-Cを使います。AtomS3R本体側のUSB-Cでは電池を充電できません。

## 2. Core2で受信を試す

1. Core2にUIFlow2ファームウェアを入れ、UIFlow2に接続します。
2. プロジェクトのメニューから **Import project from local file** を選び、`core2_joystick_visualizer.m5f2` を開きます。
3. **Run Once** で実行します。電源投入後も実行する場合は **Run Always** で保存します。
4. 初期設定ではAtom側とCore2側のチャネルはともに **6** です。

サンプルは左スティックを青、右スティックを赤で表示します。左上・右上の緑丸が左右ボタン、左下・右下の緑丸が左右スティックの押し込みです。中央上の丸は、受信中が緑、受信が途切れると赤です。

## 3. 既存プロジェクトにカスタムブロックを追加する

1. UIFlow2でCore2のプロジェクトを開きます。
2. 左のリソース欄にある **Custom (Alpha)** を選び、**＋** を押します。
3. **Upload File** で `atom_joystick_core2.m5b2` を指定し、確定します。
4. **Custom** に追加された **Atom JoyStick** のブロックを使います。既存の同名部品を更新する際も、最新版を選んで読み込みます。

| ブロック | 使い方 |
| --- | --- |
| JoyStick 受信開始 チャネル | Setupに置く。Atom側と同じチャネルを指定 |
| JoyStick 受信更新 | Loopで繰り返し実行 |
| JoyStick スティック | 左右のX/Yを選んで0〜255の値を取得 |
| JoyStick が押されている | 左右ボタン、左右スティック押し込みの状態 |
| JoyStick 受信中 | 直近250 ms以内に有効なデータを受信したか |

受信が途切れた場合、スティック値は128、ボタンは押されていない状態を返します。

## Atom側の操作

AtomS3Rの画面ボタンを押すと、**バッテリー → ジョイスティック → CHANNEL** の順に画面が切り替わります。起動時はバッテリー画面です。

- ジョイスティック画面は左が青、右が赤。四隅の緑丸は各ボタンの押し込み状態です。
- CHANNEL画面ではLボタンでチャネルを減らし、Rボタンで増やします。範囲は1〜13です。
- 設定画面を画面ボタンで離れると設定を保存します。Core2の受信開始ブロックも同じ番号にしてください。
- CH5とCH6のような隣接チャネルは信号の帯域が重なり受信できる場合があるため、本プログラムはデータにチャネル番号を含めて受信側で照合します。送信・受信を同じ版で使用してください。

## 電池電圧とLED

画面のB1/B2は台座の電圧測定値です。2.5 V未満は未接続扱いで表示を消します。これは判別用のしきい値で、電池残量の診断値ではありません。

| 表示 | 電圧 | 横のRGB LED |
| --- | --- | --- |
| Lo | 3.80 V未満 | 赤 |
| M | 3.80〜3.90 V | 緑 |
| Hi | 3.90 V超 | 青 |
| --.--V | 読み取り不可または2.5 V未満 | 消灯 |

M5Stackは長期保管の電圧を3.8〜3.9 Vと案内しています。USB充電時の台座の充電インジケーターは赤が充電中、緑が充電完了です。横のRGB LEDと充電インジケーターは別です。左右のRGB LEDとB1/B2の物理的な対応は実機で確認してください。

## うまく受信できないとき

- 双方のチャネルとファイルの版をそろえます。旧版と新版の送受信データには互換性がありません。
- Atom側が `TX` でも、ブロードキャストには受信確認がありません。Core2の受信表示で確認します。
- `WIFI ERR` が出た場合はWebTerminalに表示される初期化エラーを確認します。双方のWebTerminalには指定チャネルと実際のWi-Fiチャネルを出力します。
- 起動時のWi-Fi接続がチャネルを変更することがあります。USB接続でプログラムを転送し、Atom側は `main.py` 直接実行で試してください。
- 電池の電圧が `--.--V` の場合、台座の電源スイッチと電池の取り付けを確認します。電池を挿していない端子に電圧が表示される場合があります。

## 参考資料

- [Atom JoyStick v1.1 公式資料](https://docs.m5stack.com/en/app/Atom_JoyStick_v1.1)
- [Atom JoyStick 公式資料](https://docs.m5stack.com/en/app/Atom_JoyStick)
- [Core2 UIFlow2の書き込みと実行](https://docs.m5stack.com/en/uiflow2/m5core2/program)
- [AtomS3 UIFlow2の書き込みと実行](https://docs.m5stack.com/en/uiflow2/atoms3/program)
- [UIFlow2のプロジェクトのインポート・エクスポート](https://docs.m5stack.com/ja/uiflow2/projects/export_import)
- [M5-ESPNOW UIFlow2 Programming Guide](https://uiflow-micropython.readthedocs.io/en/2.3.5/system/m5espnow.html)
