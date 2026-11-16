# bilibili视频下载器

批量下载 B 站视频，目标分辨率 1080p（短边 ≥ 1080，竖屏 1080x1920 也算），
输出 H.264 + AAC 的 MP4。

## 文件

| 文件 | 作用 |
|---|---|
| `download_1080p.py` | 主脚本：解析目标 + 批量下载 + 合并 |
| `verify_videos.py` | 用 ffprobe 校验分辨率/编码/音轨 |
| `videos.txt` | 目标清单（一行一个） |
| `run-download.bat` | 一键：下载 + 校验 |

## 用法

```powershell
# 按 videos.txt 批量下载
python download_1080p.py --url-file videos.txt --out-dir downloads --jobs 3

# 命令行直接给目标
python download_1080p.py --targets "BV1XMsG6QEip" "立贤不立长" "https://www.bilibili.com/video/BV1Trs363ET6"

# 只看解析结果，不下载
python download_1080p.py --resolve-only --targets "立贤不立长 [2]"

# 校验
python verify_videos.py --dir downloads --expect 3

# 或双击
run-download.bat
```

## 输入格式（`videos.txt` / `--targets`）

| 写法 | 例子 | 行为 |
|---|---|---|
| 纯 BV 号 | `BV1bzsV6nEM6` | 直接拼成视频链接 |
| av 号 | `av117613736756059` | 拼成链接，并转 BV 去重 |
| 完整链接 | `https://www.bilibili.com/video/BV1Trs363ET6` | 原样使用（`?p=` 分P、`&t=` 保留） |
| 标题 / 关键词 | `立贤不立长` | 走 bilibili 搜索 API，取第 1 个结果 |
| 标题 + 序号 | `立贤不立长 [2]` | 取搜索第 2 个结果，避免撞名 |

同一视频的不同写法（BV / av / 标题）会自动合并，只下一次。

`--resolve-only` 输出示例：

```
entries: 2
[MATCH] '立贤不立长 [2]' -> https://www.bilibili.com/video/BV14xNm6bEsH  (古代皇帝立太子，为什么往往立长不立贤？ / 约士丁尼)
[MATCH] '立贤不立长 [3]' -> https://www.bilibili.com/video/BV1nxsJ6WEDf  (大型纪录片《哪怕按古代的规矩立长立贤，真巧，郭麒麟全占了》 / 国产解说)
```

## 参数

| 参数 | 说明 |
|------|------|
| `--url-file` / `--targets-file` | 目标清单文件 |
| `--targets` / `--urls` | 命令行直接给目标（BV / av / 链接 / 标题） |
| `--resolve-only` | 只打印解析出的链接，不下载 |
| `--out-dir` | 输出目录，默认 `downloads` |
| `--limit` | 只处理前 N 个 |
| `--jobs` | 并行数，默认 2 |
| `--quiet` | 只输出汇总 |
| `--summary` | 结果 JSON，默认 `download-summary.json` |
| `--cookies-from-browser` | 需要登录时才用，且只允许 `edge:Profile 2`（work1） |
| `--cookies` | 直接给 cookies.txt |
| `--ffmpeg-location` | ffmpeg 目录（不在 PATH 时） |

## 选流规则

```
bv*[width>=1080][height>=1080][width<=1920][height<=1920][vcodec^=avc1]+ba[ext=m4a]
  → 其它 fallback：H.265 / AV1、无 1080 时退到最高
→ bv*[vcodec^=avc1]+ba → b
```

- 短边 ≥1080：竖屏 `1080x1920` 也能命中；
- 长边 ≤1920：避开大会员专属的 4K / HDR / 1080P60；
- 优先 `avc1`（H.264）兼容性最好，音轨取最好的 `m4a`；
- 下载后由 ffmpeg 合并并 remux 成 MP4。

## 已知限制

- **大会员专属画质**（4K、HDR、1080P60）需要登录 + 会员，脚本不尝试绕过。
- 游客账号最高只能拿到 **1080p AVC**（`30080`），本脚本正好用这一档，所以
  **不登录也能下 1080p**。
- 标题搜索依赖 bilibili 搜索接口，偶发风控/空结果时改用 BV 号最稳。
- 合集/多 P 视频默认只下第 1 P；需要某 P 就用带 `?p=N` 的完整链接。

## 账号

默认不读任何 cookie（游客状态即可下 1080p）。
真要登录态时只允许 Edge 的 work1：`--cookies-from-browser "edge:Profile 2"`，
其它 profile（如 `Default`）会被直接拒绝。

## 依赖

- Python 3.10+，`yt-dlp`（`pip install -U yt-dlp`）
- `ffmpeg` / `ffprobe`
