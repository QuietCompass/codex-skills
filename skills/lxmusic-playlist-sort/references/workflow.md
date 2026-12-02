# 命令与数据

下面的 `SCRIPT` 指本 Skill 目录中的 `scripts/playlist.py`。用实际绝对路径替换它。`RUN` 是一次工作专用目录，建议位于 `~/.local/share/lxmusic-playlist-sort/runs/`；首次 prepare 时目录不能存在。

```bash
python SCRIPT prepare /path/lx_list.lxmc --playlist mylist --run RUN
python SCRIPT reconcile --run RUN --csv /path/results.csv
python SCRIPT map --run RUN --position 34 --track https://open.spotify.com/track/TRACK_ID --kind proxy --note '替代歌手；仅用于排序' --title '标题' --artist '歌手'
python SCRIPT snapshot --playlist spotify:playlist:PLAYLIST_ID --expected-count 79 --count-evidence '用户/网页显示79首，核对日期...' --output RUN/sorted.json
python SCRIPT restore --run RUN --snapshot RUN/sorted.json --output /path/outputs/lx_list_sorted.lxmc
```

`--position` 永远是运行快照中原始 LX 歌单的 **1-based** 位置，不是 Spotify 或报告 CSV 的行号。运行 map 后完整 TXT、manifest、运行映射快照一起更新。map 的 kind：`same-recording`（有足够录音版本证据）、`proxy`（其他版本/翻唱）、`observed-unverified`（已观察对应但录音未核实）。已有 ID 留在 ids 作为别名，preferred_id 决定下一次导入行；若发现旧 ID 错误，显式从缓存删除，不应继续留作别名。修改缓存前做副本，之后 `refresh --run RUN`。

公共 Spotify embed 是尽力读取的接口，可能变动、截断、不可访问；无登录凭据。snapshot 要求独立总数证据，拒绝数量不一致、空歌单和非 track URI。完整导出需要转换为以下 JSON，保持原始行序，再用 `snapshot --input export.json --expected-count N --count-evidence '完整导出/界面总数证据' --output RUN/sorted.json`：

```json
{"playlist_uri":"spotify:playlist:...","tracks":[{"uri":"spotify:track:22字符ID","title":"曲名","artist":"歌手"}]}
```

也接受 Spotify embed 原始 __NEXT_DATA__ JSON，便于离线重放。如果只有曲名没有 ID，先生成候选映射并核对歧义；不要凭名称自动恢复。Spotify 重复 URI 或多个已确认别名对应同一 LX 条目只使用首次出现位置。

导入失败 CSV 支持 Soundiiz 式 UTF-8/BOM 逗号分隔 `title,artist,album,isrc,isFound`。其他格式先明确转换；isFound 接受 true/false、1/0、yes/no。failures.json 中 candidate_original_positions 是名称精确归一化候选，不是自动确认；多候选/无候选都要结合历史 manifest 核对。

## 状态结构

- 全局 mappings.json：version、tracks（稳定 key → 映射）、duplicates（明确认定同一歌曲的 key 数组）。key 哈希 source/id/name/singer/interval/albumName；版本字段变化使旧映射不再自动命中。映射含 ids、preferred_id、kind、note、spotify_title/artist、checked_at。重复组不得重叠；同组保留歌单首次出现的条目。仅完全相同 key 自动去重，跨来源只能通过显式组。
- RUN/source.lxmc：原始字节快照；run.json 含 SHA256、原路径、歌单 ID。
- complete.txt：完整导入文本；import_manifest.json：每一导入行及原位置；mappings.json：冻结运行映射。
- sorted.json：已核对数量的有序 Spotify 快照；unmatched.json：需要核对的 Spotify 条目。
- restore_report.json 与输出旁 .report.json：完整排序、匹配、缺失、重复、哈希记录。

替代项不需要再额外追加一个原曲行。未找到 Spotify 对应的曲目仍保留在 TXT 和最终 LX；它们在 Spotify 可能导入失败，恢复时按原邻接关系补回。多个不同 LX 曲目映到同一 Spotify ID 会触发歧义，不应强行去重；需要调整映射或明确用户希望的处理。

## 验证

运行 `python SCRIPT --help` 查看全部参数。技能内 `scripts/test_playlist.py` 使用临时文件测试不同版本、源文件保护、丢失歌曲插入、跨来源明确去重、截断/未映射拒绝等。实际回填另做源 SHA256、全部非目标歌单和原始歌曲对象比较。

## 换机器

安装 Skill 只迁移指令和代码。个人映射与运行位于数据目录，需通过自己的备份单独迁移；不要将含个人歌单的运行快照提交到公共仓库。新机器上 source_path 可能仍是旧路径，建议使用新机器上的原存档重新 prepare。已有数据先比较合并，避免覆盖。
