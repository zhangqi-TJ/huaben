# 宋元话本与明代拟话本语料库

收录 83 篇校勘文本，其中宋元组 33 篇，明代组 50 篇。组别依论文所用传本划分。各篇的底本来源、篇名和文件路径见 [篇目表](corpus/works.csv)。

## 读取数据

- [SQLite 数据库](corpus/huaben.sqlite3) 中的 works、paragraphs 分别记录篇目及段落。完整正文见 [texts](corpus/texts)，编码为 UTF-8。
- [文体分层](corpus/text_layers.json) 和 [韵散区间](corpus/text_form_spans.csv) 保留篇首、篇中与篇末的文体标记。[逐篇统计](corpus/work_form_features.csv) 记录基础分层结果。
- [数据库分析范围](corpus/analysis_scopes.json) 与 [排除区间](corpus/analysis_exclusions.csv) 供通用检索。analysis_segments 视图按库内范围返回保留片段。
- [论文范围](corpus/paper_ranges.csv) 记录论文复核后的故事起止、题材和文本摘要值。复算情感和实体时按这一表的起、止截取故事，保留头回和故事中的韵文。分析语言风格时再排除故事中韵文。开篇与收尾研究使用全文，论文对末首诗的另行复核见技术附录 F2。

偏移量按 Unicode 字符计，从零开始，含起点不含终点。用原始 UTF-8 字节核对 SHA-256 后再解码，请勿预先删空格、合并换行或繁简转换。

## 核验

下载完整仓库，在根目录运行以下命令。使用 Python 3.10 或更高版本的标准库。

```sh
python -B scripts/validate_corpus.py
```

脚本以只读方式核对 SQLite、正文、分层、范围与导出表。论文与配套实验材料另附。
