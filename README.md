# DownloadTools

各种视频/资源批量下载脚本的集合。

```
DownloadTools/
├─ bilibili视频下载器/   # B 站批量下载（1080p，BV号/av号/链接/标题都行）
├─ douyin下载器/         # 抖音批量下载（免登录，最高 720p）
├─ 种子下载器/           # BT 种子/magnet 批量下载（aria2 引擎）
├─ 其他下载器/           # 其他站点（待扩充）
├─ 3d-asset-downloader/  # 3D 场景/模型/材质/HDRI 下载 skill
├─ git相关/              # git 常用操作、代理与凭据说明
└─ README.md             # 本文件
```

## bilibili视频下载器

一行一个目标，支持 **纯 BV 号 / av 号 / 完整链接 / 标题关键词**，批量下载 1080p
（H.264 + AAC，MP4），自带 ffprobe 校验。

```powershell
cd bilibili视频下载器
python download_1080p.py --url-file videos.txt --out-dir downloads --jobs 3
python verify_videos.py --dir downloads --expect 3
```

详见 [bilibili视频下载器/README.md](bilibili视频下载器/README.md)。

## douyin下载器

抖音视频批量下载，支持 **分享文案 / 短链 / 完整链接 / 19 位 ID**。
无需登录、无需 cookie、无需签名（走移动端 feed 接口）。

```powershell
cd douyin下载器
python douyin_download.py --url-file douyin.txt --out-dir downloads --jobs 3
python verify_videos.py --dir downloads
```

游客最高只能拿 **720p**（1080p 需登录，脚本不读 cookie）。
详见 [douyin下载器/README.md](douyin下载器/README.md)。

## 种子下载器

BT 种子 / magnet 批量下载。协议部分交给成熟的 **aria2** 引擎，脚本只负责清单解析、
多种子共享一个引擎、实时进度、断点续传、去重和校验。

```powershell
cd 种子下载器
winget install --id aria2.aria2     # 只需一次
python bt_download.py --url-file bt.txt --out-dir downloads
python verify_torrent.py --dir downloads
```

详见 [种子下载器/README.md](种子下载器/README.md)。

## 其他下载器

给其他站点留的位置，目前见 [其他下载器/README.md](其他下载器/README.md)。

## 3d-asset-downloader（3D 场景/资产下载）

OpenCode skill，覆盖 **Sketchfab、Poly Haven、Fab、Unity Asset Store** 等站点的
3D 场景/模型/材质/HDRI 下载。

- **Sketchfab**：浏览器登录态 + archive 直链批量下载；GLB/USDZ；4K/2K/1K；
  自动处理 429 限流和 400 降级；附带批量取直链的 JS。
- **Poly Haven**：CC0 公共 API，模型/贴图/HDRI 直下，无需登录。
- **Fab / Unity**：登录/handoff 或编辑器导入，不做硬爬。
- 附：各站点下载路线、CC0/CC-BY/NC/SA 授权说明、Blender Decimate 轻量化脚本。

安装：把 `3d-asset-downloader/` 复制到 `~/.config/opencode/skills/`（全局）或
项目的 `.opencode/skills/`，重载后即可用 `@3d-asset-downloader` 调用。

```powershell
# Poly Haven 模型
python 3d-asset-downloader/scripts/polyhaven_download.py `
  --type models --ids modular_factory_facade --res 2k --out assets/polyhaven

# 重场景 Decimate + 轻量 .blend
blender -b -P 3d-asset-downloader/scripts/blender_lite.py -- input.glb output.blend 0.2
```

详见 [3d-asset-downloader/SKILL.md](3d-asset-downloader/SKILL.md)。

## git相关

代理、凭据、常用命令：见 [git相关/README.md](git相关/README.md)。

## 环境

- Python 3.10+
- `pip install -U yt-dlp`
- `pip install requests`
- `ffmpeg` / `ffprobe` 在 PATH 中
- 种子下载额外需要 `aria2`（`winget install --id aria2.aria2`）

## 免责声明

仅用于下载你有权访问、且允许离线保存的内容。请遵守站点服务条款与当地法律，
不要用于二次分发或规避付费。
