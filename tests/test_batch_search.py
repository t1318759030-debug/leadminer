"""
批量搜索功能测试
"""
import pytest
import csv
import io
from app.routers.batch_search import _parse_csv


class TestParseCSV:
    def test_parse_csv_basic(self):
        """基本 CSV 解析"""
        output = io.StringIO()
        writer = csv.writer(output)
        writer.writerow(["keywords", "location"])
        writer.writerow(["软件开发", "上海"])
        writer.writerow(["人工智能", "北京"])

        content = output.getvalue().encode("utf-8")
        rows = _parse_csv(content, "test.csv")

        assert len(rows) == 2
        assert rows[0]["keywords"] == "软件开发"
        assert rows[0]["location"] == "上海"

    def test_parse_csv_empty_rows(self):
        """空行被过滤"""
        output = io.StringIO()
        writer = csv.writer(output)
        writer.writerow(["keywords"])
        writer.writerow(["软件开发"])
        writer.writerow([""])  # 空行

        content = output.getvalue().encode("utf-8")
        rows = _parse_csv(content, "test.csv")

        assert len(rows) == 1

    def test_parse_csv_with_bom(self):
        """处理 UTF-8 BOM"""
        output = io.StringIO()
        writer = csv.writer(output)
        writer.writerow(["keywords"])
        writer.writerow(["测试"])

        # 添加 BOM
        content = b"\xef\xbb\xbf" + output.getvalue().encode("utf-8")
        rows = _parse_csv(content, "test.csv")

        assert len(rows) == 1
        assert rows[0]["keywords"] == "测试"

    def test_parse_csv_whitespace_only_rows(self):
        """纯空格行被过滤"""
        output = io.StringIO()
        writer = csv.writer(output)
        writer.writerow(["keywords", "location"])
        writer.writerow(["  ", "  "])  # 只有空格
        writer.writerow(["有效数据", "上海"])

        content = output.getvalue().encode("utf-8")
        rows = _parse_csv(content, "test.csv")

        assert len(rows) == 1
        assert rows[0]["keywords"] == "有效数据"


class TestBatchSearchValidation:
    def test_csv_with_many_columns(self):
        """多列 CSV 正常解析"""
        output = io.StringIO()
        writer = csv.writer(output)
        writer.writerow(["keywords", "location", "industry", "extra"])
        writer.writerow(["软件", "上海", "科技", "额外数据"])

        content = output.getvalue().encode("utf-8")
        rows = _parse_csv(content, "test.csv")

        assert len(rows) == 1
        assert rows[0]["extra"] == "额外数据"
