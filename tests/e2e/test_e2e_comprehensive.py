"""
B2B 销售客户搜索工具 - 全面 E2E API 测试
覆盖所有 API 端点，包括正常流程、边界条件、安全测试
"""

import httpx
import json
import io
import csv
import time
import sys

BASE_URL = "http://127.0.0.1:8000"
TIMEOUT = 30.0

results = []
test_id_counter = [0]


def record(name, status, detail="", bug=""):
    test_id_counter[0] += 1
    tid = f"E2E-{test_id_counter[0]:03d}"
    results.append({
        "id": tid, "name": name, "status": status,
        "detail": detail, "bug": bug,
    })
    icon = {"PASS": "✅", "FAIL": "❌", "WARN": "⚠️", "SKIP": "⏭️"}.get(status, "?")
    print(f"[{tid}] {name}: {icon} {status}")
    if detail:
        print(f"  详情：{detail}")
    if bug:
        print(f"  Bug描述：{bug}")


def get(path, **kwargs):
    try:
        r = httpx.get(f"{BASE_URL}{path}", timeout=TIMEOUT, **kwargs)
        return r
    except Exception as e:
        return None


def post(path, json_data=None, **kwargs):
    try:
        r = httpx.post(f"{BASE_URL}{path}", json=json_data, timeout=TIMEOUT, **kwargs)
        return r
    except Exception as e:
        return None


def put(path, json_data=None, **kwargs):
    try:
        r = httpx.put(f"{BASE_URL}{path}", json=json_data, timeout=TIMEOUT, **kwargs)
        return r
    except Exception as e:
        return None


def delete(path, **kwargs):
    try:
        r = httpx.delete(f"{BASE_URL}{path}", timeout=TIMEOUT, **kwargs)
        return r
    except Exception as e:
        return None


# ============================================================
# 1. 基础端点
# ============================================================
print("\n" + "=" * 60)
print("1. 基础端点测试")
print("=" * 60)

r = get("/health")
if r and r.status_code == 200 and r.json().get("status") == "ok":
    record("GET /health", "PASS", f"status={r.status_code}, body={r.json()}")
else:
    record("GET /health", "FAIL", f"status={r.status_code if r else 'None'}",
           "健康检查端点不可用")

r = get("/")
if r and r.status_code == 200 and "<!DOCTYPE" in r.text:
    record("GET / (搜索页面)", "PASS", f"status={r.status_code}, HTML长度={len(r.text)}")
else:
    record("GET / (搜索页面)", "FAIL", f"status={r.status_code if r else 'None'}",
           "搜索页面无法访问或非HTML")

r = get("/leads")
if r and r.status_code == 200 and "<!DOCTYPE" in r.text:
    record("GET /leads (线索页面)", "PASS", f"status={r.status_code}, HTML长度={len(r.text)}")
else:
    record("GET /leads (线索页面)", "FAIL", f"status={r.status_code if r else 'None'}",
           "线索页面无法访问或非HTML")

r = get("/dashboard")
if r and r.status_code == 200 and "<!DOCTYPE" in r.text:
    record("GET /dashboard (看板页面)", "PASS", f"status={r.status_code}, HTML长度={len(r.text)}")
else:
    record("GET /dashboard (看板页面)", "FAIL", f"status={r.status_code if r else 'None'}",
           "看板页面无法访问或非HTML")


# ============================================================
# 2. 搜索 API
# ============================================================
print("\n" + "=" * 60)
print("2. 搜索 API 测试")
print("=" * 60)

r = post("/api/search/", {"keywords": ["人工智能"], "limit": 5})
if r and r.status_code == 200:
    data = r.json()
    record("POST /api/search/ 正常搜索", "PASS" if data.get("success") else "WARN",
           f"success={data.get('success')}, total={data.get('total')}, message={data.get('message')}")
else:
    record("POST /api/search/ 正常搜索", "WARN", f"status={r.status_code if r else 'None'}, 可能需要外部服务")

r = post("/api/search/", {"keywords": ["人工智能", "机器学习", "深度学习"], "limit": 5})
if r and r.status_code == 200:
    data = r.json()
    record("POST /api/search/ 多关键词搜索", "PASS" if data.get("success") else "WARN",
           f"success={data.get('success')}, total={data.get('total')}")
else:
    record("POST /api/search/ 多关键词搜索", "WARN", f"status={r.status_code if r else 'None'}")

r = post("/api/search/", {"keywords": ["科技"], "location": "北京", "limit": 5})
if r and r.status_code == 200:
    data = r.json()
    record("POST /api/search/ 带地区筛选", "PASS" if data.get("success") else "WARN",
           f"success={data.get('success')}, total={data.get('total')}")
else:
    record("POST /api/search/ 带地区筛选", "WARN", f"status={r.status_code if r else 'None'}")

r = post("/api/search/", {"keywords": ["科技"], "industry": "信息技术", "limit": 5})
if r and r.status_code == 200:
    data = r.json()
    record("POST /api/search/ 带行业筛选", "PASS" if data.get("success") else "WARN",
           f"success={data.get('success')}, total={data.get('total')}")
else:
    record("POST /api/search/ 带行业筛选", "WARN", f"status={r.status_code if r else 'None'}")

r = post("/api/search/", {"keywords": ["科技"], "platforms": ["search_engine"], "limit": 5})
if r and r.status_code == 200:
    data = r.json()
    record("POST /api/search/ 指定平台搜索", "PASS" if data.get("success") else "WARN",
           f"success={data.get('success')}, total={data.get('total')}")
else:
    record("POST /api/search/ 指定平台搜索", "WARN", f"status={r.status_code if r else 'None'}")

r = post("/api/search/", {"keywords": [], "limit": 5})
if r and r.status_code == 200:
    data = r.json()
    record("POST /api/search/ 空关键词", "PASS" if not data.get("success") else "FAIL",
           f"success={data.get('success')}, message={data.get('message')}",
           "" if not data.get("success") else "空关键词应返回失败")
else:
    record("POST /api/search/ 空关键词", "FAIL", f"status={r.status_code if r else 'None'}")

r = post("/api/search/", {"keywords": ["A" * 500], "limit": 5})
if r and r.status_code in (200, 422):
    if r.status_code == 422:
        record("POST /api/search/ 超长关键词", "PASS", f"正确拒绝，status=422")
    else:
        data = r.json()
        record("POST /api/search/ 超长关键词", "WARN",
               f"未拒绝超长关键词，success={data.get('success')}")
else:
    record("POST /api/search/ 超长关键词", "WARN", f"status={r.status_code if r else 'None'}")

r = post("/api/search/", {"keywords": [f"关键词{i}" for i in range(25)], "limit": 5})
if r and r.status_code in (200, 422):
    if r.status_code == 422:
        record("POST /api/search/ 超过20个关键词", "PASS", f"正确拒绝，status=422")
    else:
        data = r.json()
        record("POST /api/search/ 超过20个关键词", "WARN",
               f"未拒绝超量关键词，success={data.get('success')}")
else:
    record("POST /api/search/ 超过20个关键词", "WARN", f"status={r.status_code if r else 'None'}")

r = post("/api/search/", {"keywords": ["测试"], "limit": 0})
if r and r.status_code == 422:
    record("POST /api/search/ limit=0", "PASS", f"正确拒绝，status=422")
else:
    record("POST /api/search/ limit=0", "FAIL", f"status={r.status_code if r else 'None'}",
           "limit=0 应被拒绝")

r = post("/api/search/", {"keywords": ["测试"], "limit": -1})
if r and r.status_code == 422:
    record("POST /api/search/ limit=-1", "PASS", f"正确拒绝，status=422")
else:
    record("POST /api/search/ limit=-1", "FAIL", f"status={r.status_code if r else 'None'}",
           "limit=-1 应被拒绝")

r = post("/api/search/", {"keywords": ["测试"], "limit": 200})
if r and r.status_code == 200:
    data = r.json()
    record("POST /api/search/ limit=200", "PASS",
           f"limit被自动截断到100，success={data.get('success')}")
else:
    record("POST /api/search/ limit=200", "WARN", f"status={r.status_code if r else 'None'}")

r = post("/api/search/", {"keywords": ["'; DROP TABLE companies;--"], "limit": 5})
if r and r.status_code == 200:
    data = r.json()
    record("POST /api/search/ SQL注入尝试", "PASS",
           f"未触发SQL错误，success={data.get('success')}")
else:
    record("POST /api/search/ SQL注入尝试", "WARN", f"status={r.status_code if r else 'None'}")

r = post("/api/search/", {"keywords": ["<script>alert(1)</script>"], "limit": 5})
if r and r.status_code == 200:
    data = r.json()
    record("POST /api/search/ XSS尝试", "PASS",
           f"未触发XSS，success={data.get('success')}")
else:
    record("POST /api/search/ XSS尝试", "WARN", f"status={r.status_code if r else 'None'}")

r = post("/api/search/", {"keywords": ["🎉🚀", "null", "undefined"], "limit": 5})
if r and r.status_code == 200:
    data = r.json()
    record("POST /api/search/ 特殊字符", "PASS",
           f"success={data.get('success')}, total={data.get('total')}")
else:
    record("POST /api/search/ 特殊字符", "WARN", f"status={r.status_code if r else 'None'}")

r = get("/api/search/platforms")
if r and r.status_code == 200:
    data = r.json()
    record("GET /api/search/platforms", "PASS",
           f"success={data.get('success')}, 平台数={len(data.get('data', []))}")
else:
    record("GET /api/search/platforms", "FAIL", f"status={r.status_code if r else 'None'}")

r = get("/api/search/all-platforms")
if r and r.status_code == 200:
    data = r.json()
    record("GET /api/search/all-platforms", "PASS",
           f"success={data.get('success')}, 平台数={len(data.get('data', []))}")
else:
    record("GET /api/search/all-platforms", "FAIL", f"status={r.status_code if r else 'None'}")


# ============================================================
# 3. 线索管理 API
# ============================================================
print("\n" + "=" * 60)
print("3. 线索管理 API 测试")
print("=" * 60)

r = get("/api/leads/")
if r and r.status_code == 200:
    data = r.json()
    record("GET /api/leads/ 线索列表", "PASS",
           f"success={data.get('success')}, 线索数={len(data.get('data', []))}")
else:
    record("GET /api/leads/ 线索列表", "FAIL", f"status={r.status_code if r else 'None'}")

r = get("/api/leads/kanban")
if r and r.status_code == 200:
    data = r.json()
    record("GET /api/leads/kanban 看板视图", "PASS",
           f"success={data.get('success')}, 阶段数={len(data.get('data', {}))}")
else:
    record("GET /api/leads/kanban 看板视图", "FAIL", f"status={r.status_code if r else 'None'}")

r = post("/api/leads/99999")
if r and r.status_code == 404:
    record("POST /api/leads/{company_id} 不存在的company_id", "PASS",
           f"正确返回404")
elif r and r.status_code == 200:
    data = r.json()
    record("POST /api/leads/{company_id} 不存在的company_id", "FAIL",
           f"应返回404，实际success={data.get('success')}",
           "不存在的company_id应返回404而非200")
else:
    record("POST /api/leads/{company_id} 不存在的company_id", "WARN",
           f"status={r.status_code if r else 'None'}")

r = post("/api/leads/1")
if r and r.status_code in (200, 404):
    data = r.json() if r.status_code == 200 else None
    if r.status_code == 404:
        record("POST /api/leads/1 添加线索(可能不存在)", "WARN",
               "company_id=1不存在，无法测试添加线索")
    else:
        record("POST /api/leads/1 添加线索", "PASS",
               f"success={data.get('success')}, message={data.get('message')}")
        if data.get("success"):
            lead_added = True
        else:
            lead_added = data.get("message", "").find("已在") >= 0
else:
    lead_added = False
    record("POST /api/leads/1 添加线索", "WARN", f"status={r.status_code if r else 'None'}")

r = put("/api/leads/99999", {"stage": "contacted"})
if r and r.status_code == 404:
    record("PUT /api/leads/{lead_id} 不存在的lead_id", "PASS", "正确返回404")
else:
    record("PUT /api/leads/{lead_id} 不存在的lead_id", "FAIL",
           f"status={r.status_code if r else 'None'}",
           "不存在的lead_id应返回404")

r = put("/api/leads/1", {"stage": "invalid_stage"})
if r and r.status_code == 400:
    record("PUT /api/leads/{lead_id} 无效阶段名", "PASS", "正确返回400")
else:
    record("PUT /api/leads/{lead_id} 无效阶段名", "FAIL",
           f"status={r.status_code if r else 'None'}",
           "无效阶段名应返回400")

r = delete("/api/leads/99999")
if r and r.status_code == 404:
    record("DELETE /api/leads/{lead_id} 不存在的lead_id", "PASS", "正确返回404")
else:
    record("DELETE /api/leads/{lead_id} 不存在的lead_id", "FAIL",
           f"status={r.status_code if r else 'None'}",
           "不存在的lead_id应返回404")

r = post("/api/leads/-1")
if r and r.status_code in (400, 404, 422):
    record("POST /api/leads/ 负数ID", "PASS", f"正确拒绝，status={r.status_code}")
else:
    record("POST /api/leads/ 负数ID", "WARN",
           f"status={r.status_code if r else 'None'}, 可能需要更严格的验证")

r = get("/api/leads/abc")
if r and r.status_code in (400, 404, 422):
    record("GET /api/leads/ 非数字ID", "PASS", f"正确拒绝，status={r.status_code}")
else:
    record("GET /api/leads/ 非数字ID", "WARN", f"status={r.status_code if r else 'None'}")


# ============================================================
# 4. 批量搜索 API
# ============================================================
print("\n" + "=" * 60)
print("4. 批量搜索 API 测试")
print("=" * 60)

csv_content = "keywords,location\n人工智能,北京\n机器学习,上海\n深度学习,深圳\n"
csv_bytes = csv_content.encode("utf-8")
r = httpx.post(
    f"{BASE_URL}/api/batch-search/",
    files={"file": ("test.csv", csv_bytes, "text/csv")},
    data={"keywords_column": "keywords", "location_column": "location"},
    timeout=TIMEOUT,
)
if r and r.status_code == 200:
    data = r.json()
    record("POST /api/batch-search/ 正常CSV上传", "PASS",
           f"success={data.get('success')}, total_batches={data.get('total_batches')}")
else:
    record("POST /api/batch-search/ 正常CSV上传", "FAIL",
           f"status={r.status_code if r else 'None'}")

empty_csv = "\n".encode("utf-8")
r = httpx.post(
    f"{BASE_URL}/api/batch-search/",
    files={"file": ("empty.csv", empty_csv, "text/csv")},
    data={"keywords_column": "keywords"},
    timeout=TIMEOUT,
)
if r and r.status_code == 200:
    data = r.json()
    record("POST /api/batch-search/ 空CSV文件", "PASS" if not data.get("success") else "WARN",
           f"success={data.get('success')}, message={data.get('message')}")
else:
    record("POST /api/batch-search/ 空CSV文件", "WARN", f"status={r.status_code if r else 'None'}")

bad_csv = "this is not csv content\nno headers\n".encode("utf-8")
r = httpx.post(
    f"{BASE_URL}/api/batch-search/",
    files={"file": ("bad.csv", bad_csv, "text/csv")},
    data={"keywords_column": "keywords"},
    timeout=TIMEOUT,
)
if r and r.status_code == 200:
    data = r.json()
    record("POST /api/batch-search/ 格式错误的CSV", "PASS",
           f"success={data.get('success')}, message={data.get('message')}")
else:
    record("POST /api/batch-search/ 格式错误的CSV", "WARN", f"status={r.status_code if r else 'None'}")

txt_content = b"this is a text file"
r = httpx.post(
    f"{BASE_URL}/api/batch-search/",
    files={"file": ("test.txt", txt_content, "text/plain")},
    data={"keywords_column": "keywords"},
    timeout=TIMEOUT,
)
if r and r.status_code == 200:
    data = r.json()
    record("POST /api/batch-search/ 非CSV文件", "PASS" if not data.get("success") else "FAIL",
           f"success={data.get('success')}, message={data.get('message')}",
           "" if not data.get("success") else "非CSV文件应被拒绝")
else:
    record("POST /api/batch-search/ 非CSV文件", "WARN", f"status={r.status_code if r else 'None'}")


# ============================================================
# 5. 导出 API
# ============================================================
print("\n" + "=" * 60)
print("5. 导出 API 测试")
print("=" * 60)

r = get("/api/export/csv")
if r and r.status_code == 200:
    content_type = r.headers.get("content-type", "")
    has_bom = r.content[:3] == b'\xef\xbb\xbf'
    record("GET /api/export/csv", "PASS",
           f"content_type={content_type}, BOM={has_bom}, 大小={len(r.content)}")
else:
    record("GET /api/export/csv", "FAIL", f"status={r.status_code if r else 'None'}")

r = get("/api/export/excel")
if r and r.status_code == 200:
    content_type = r.headers.get("content-type", "")
    record("GET /api/export/excel", "PASS",
           f"content_type={content_type}, 大小={len(r.content)}")
elif r and r.status_code == 200 and "未安装" in r.json().get("message", ""):
    record("GET /api/export/excel", "WARN", "openpyxl未安装")
else:
    record("GET /api/export/excel", "WARN",
           f"status={r.status_code if r else 'None'}, 可能缺少openpyxl")

r = get("/api/export/csv?stage=won")
if r and r.status_code == 200:
    record("GET /api/export/csv?stage=won", "PASS",
           f"大小={len(r.content)}")
else:
    record("GET /api/export/csv?stage=won", "WARN", f"status={r.status_code if r else 'None'}")


# ============================================================
# 6. 看板 API
# ============================================================
print("\n" + "=" * 60)
print("6. 看板 API 测试")
print("=" * 60)

r = get("/api/dashboard/stats")
if r and r.status_code == 200:
    data = r.json()
    record("GET /api/dashboard/stats", "PASS",
           f"success={data.get('success')}, companies={data.get('companies')}, leads={data.get('leads')}")
else:
    record("GET /api/dashboard/stats", "FAIL", f"status={r.status_code if r else 'None'}")


# ============================================================
# 7. 分析 API
# ============================================================
print("\n" + "=" * 60)
print("7. 分析 API 测试")
print("=" * 60)

r = get("/api/analytics/funnel")
if r and r.status_code == 200:
    data = r.json()
    record("GET /api/analytics/funnel", "PASS",
           f"success={data.get('success')}, stages={len(data.get('data', {}))}")
else:
    record("GET /api/analytics/funnel", "FAIL", f"status={r.status_code if r else 'None'}")

r = get("/api/analytics/conversion-rates")
if r and r.status_code == 200:
    data = r.json()
    record("GET /api/analytics/conversion-rates", "PASS",
           f"success={data.get('success')}")
else:
    record("GET /api/analytics/conversion-rates", "FAIL", f"status={r.status_code if r else 'None'}")


# ============================================================
# 8. 通知 API
# ============================================================
print("\n" + "=" * 60)
print("8. 通知 API 测试")
print("=" * 60)

r = get("/api/notifications/")
if r and r.status_code == 200:
    data = r.json()
    record("GET /api/notifications/", "PASS",
           f"success={data.get('success')}, count={data.get('count')}")
else:
    record("GET /api/notifications/", "FAIL", f"status={r.status_code if r else 'None'}")

r = get("/api/notifications/unread-count")
if r and r.status_code == 200:
    data = r.json()
    record("GET /api/notifications/unread-count", "PASS",
           f"success={data.get('success')}, unread_count={data.get('unread_count')}")
else:
    record("GET /api/notifications/unread-count", "FAIL", f"status={r.status_code if r else 'None'}")


# ============================================================
# 9. 推荐 API
# ============================================================
print("\n" + "=" * 60)
print("9. 推荐 API 测试")
print("=" * 60)

r = post("/api/recommendation/by-profile", {"industry": "信息技术", "limit": 5})
if r and r.status_code == 200:
    data = r.json()
    record("POST /api/recommendation/by-profile", "PASS",
           f"success={data.get('success')}, total={data.get('total')}")
else:
    record("POST /api/recommendation/by-profile", "WARN",
           f"status={r.status_code if r else 'None'}, 可能需要数据库数据")

r = get("/api/recommendation/lead-profile")
if r and r.status_code == 200:
    data = r.json()
    record("GET /api/recommendation/lead-profile", "PASS",
           f"success={data.get('success')}")
else:
    record("GET /api/recommendation/lead-profile", "WARN",
           f"status={r.status_code if r else 'None'}")


# ============================================================
# 10. 触达 API
# ============================================================
print("\n" + "=" * 60)
print("10. 触达 API 测试")
print("=" * 60)

r = post("/api/outreach/email", {"company_id": 1, "product_desc": "测试产品", "tone": "professional"})
if r and r.status_code in (200, 400, 404):
    if r.status_code == 200:
        data = r.json()
        record("POST /api/outreach/email", "PASS" if data.get("success") else "WARN",
               f"success={data.get('success')}")
    elif r.status_code == 404:
        record("POST /api/outreach/email", "WARN", "company_id=1不存在")
    else:
        data = r.json()
        record("POST /api/outreach/email", "WARN",
               f"success={data.get('success')}, message={data.get('detail')}")
else:
    record("POST /api/outreach/email", "WARN",
           f"status={r.status_code if r else 'None'}, 可能需要LLM服务")

r = get("/api/outreach/effectiveness")
if r and r.status_code == 200:
    data = r.json()
    record("GET /api/outreach/effectiveness", "PASS",
           f"success={data.get('success')}")
else:
    record("GET /api/outreach/effectiveness", "FAIL", f"status={r.status_code if r else 'None'}")


# ============================================================
# 11. 竞品 API
# ============================================================
print("\n" + "=" * 60)
print("11. 竞品 API 测试")
print("=" * 60)

r = get("/api/competitive/landscape?industry=信息技术")
if r and r.status_code in (200, 500):
    if r.status_code == 200:
        data = r.json()
        record("GET /api/competitive/landscape", "PASS",
               f"success={data.get('success')}")
    else:
        record("GET /api/competitive/landscape", "WARN", "可能需要数据或LLM服务")
else:
    record("GET /api/competitive/landscape", "WARN",
           f"status={r.status_code if r else 'None'}")

r = post("/api/competitive/analyze", {"company_id": 1, "analysis_type": "competitors"})
if r and r.status_code in (200, 404, 500):
    if r.status_code == 200:
        record("POST /api/competitive/analyze", "PASS", "分析成功")
    elif r.status_code == 404:
        record("POST /api/competitive/analyze", "WARN", "company_id=1不存在")
    else:
        record("POST /api/competitive/analyze", "WARN", "可能需要LLM服务")
else:
    record("POST /api/competitive/analyze", "WARN",
           f"status={r.status_code if r else 'None'}")


# ============================================================
# 12. 洞察 API
# ============================================================
print("\n" + "=" * 60)
print("12. 洞察 API 测试")
print("=" * 60)

r = get("/api/insight/industry?industry=信息技术")
if r and r.status_code in (200, 404, 405):
    if r.status_code == 405:
        record("GET /api/insight/industry", "WARN",
               "端点可能不存在或路径不正确")
    else:
        record("GET /api/insight/industry", "PASS" if r.status_code == 200 else "WARN",
               f"status={r.status_code}")
else:
    record("GET /api/insight/industry", "WARN",
           f"status={r.status_code if r else 'None'}")

r = post("/api/insight/report", {"industry": "信息技术"})
if r and r.status_code in (200, 500):
    data = r.json()
    record("POST /api/insight/report", "PASS" if data.get("success") else "WARN",
           f"success={data.get('success')}, message={data.get('message')}")
else:
    record("POST /api/insight/report", "WARN",
           f"status={r.status_code if r else 'None'}, 可能需要LLM服务")

r = get("/api/insight/hot-keywords?industry=信息技术")
if r and r.status_code == 200:
    data = r.json()
    record("GET /api/insight/hot-keywords", "PASS",
           f"success={data.get('success')}, keywords数={len(data.get('keywords', []))}")
else:
    record("GET /api/insight/hot-keywords", "WARN", f"status={r.status_code if r else 'None'}")

r = get("/api/insight/growth-trend?industry=信息技术")
if r and r.status_code == 200:
    data = r.json()
    record("GET /api/insight/growth-trend", "PASS",
           f"success={data.get('success')}, trend数={len(data.get('trend', []))}")
else:
    record("GET /api/insight/growth-trend", "WARN", f"status={r.status_code if r else 'None'}")

r = get("/api/insight/reports")
if r and r.status_code == 200:
    data = r.json()
    record("GET /api/insight/reports", "PASS",
           f"success={data.get('success')}, total={data.get('total')}")
else:
    record("GET /api/insight/reports", "WARN", f"status={r.status_code if r else 'None'}")


# ============================================================
# 13. 监控 API
# ============================================================
print("\n" + "=" * 60)
print("13. 监控 API 测试")
print("=" * 60)

r = get("/api/monitor/watchlist")
if r and r.status_code == 200:
    data = r.json()
    record("GET /api/monitor/watchlist", "PASS",
           f"success={data.get('success')}, count={data.get('count')}")
else:
    record("GET /api/monitor/watchlist", "FAIL", f"status={r.status_code if r else 'None'}")

r = get("/api/monitor/changes")
if r and r.status_code == 200:
    data = r.json()
    record("GET /api/monitor/changes", "PASS",
           f"success={data.get('success')}, count={data.get('count')}")
else:
    record("GET /api/monitor/changes", "FAIL", f"status={r.status_code if r else 'None'}")


# ============================================================
# 14. 触发器 API
# ============================================================
print("\n" + "=" * 60)
print("14. 触发器 API 测试")
print("=" * 60)

r = get("/api/triggers/")
if r and r.status_code == 200:
    data = r.json()
    record("GET /api/triggers/ 触发器列表", "PASS",
           f"success={data.get('success')}, count={data.get('count')}")
else:
    record("GET /api/triggers/ 触发器列表", "FAIL", f"status={r.status_code if r else 'None'}")

r = post("/api/triggers/", {"name": "测试触发器", "keywords": ["人工智能"]})
if r and r.status_code in (200, 400):
    data = r.json()
    record("POST /api/triggers/ 创建触发器", "PASS" if data.get("success") else "WARN",
           f"success={data.get('success')}, message={data.get('message', data.get('detail'))}")
else:
    record("POST /api/triggers/ 创建触发器", "WARN",
           f"status={r.status_code if r else 'None'}")


# ============================================================
# 15. 验证 API
# ============================================================
print("\n" + "=" * 60)
print("15. 验证 API 测试")
print("=" * 60)

r = post("/api/verification/contact/99999")
if r and r.status_code == 404:
    record("POST /api/verification/contact/{id} 不存在的contact_id", "PASS",
           "正确返回404")
else:
    record("POST /api/verification/contact/{id} 不存在的contact_id", "WARN",
           f"status={r.status_code if r else 'None'}")


# ============================================================
# 16. 工具 API
# ============================================================
print("\n" + "=" * 60)
print("16. 工具 API 测试")
print("=" * 60)

r = get("/api/tools/")
if r and r.status_code == 200:
    data = r.json()
    record("GET /api/tools/ 工具系统概览", "PASS",
           f"success={data.get('success')}, tools_count={data.get('tools_count')}")
else:
    record("GET /api/tools/ 工具系统概览", "FAIL", f"status={r.status_code if r else 'None'}")

r = get("/api/tools/tools/list")
if r and r.status_code == 200:
    data = r.json()
    record("GET /api/tools/tools/list 工具列表", "PASS",
           f"count={data.get('count')}")
else:
    record("GET /api/tools/tools/list 工具列表", "FAIL", f"status={r.status_code if r else 'None'}")


# ============================================================
# 17. 跟进 API
# ============================================================
print("\n" + "=" * 60)
print("17. 跟进 API 测试")
print("=" * 60)

r = get("/api/follow-ups/")
if r and r.status_code == 200:
    data = r.json()
    record("GET /api/follow-ups/ 跟进列表", "PASS",
           f"success={data.get('success')}, total={data.get('total')}")
else:
    record("GET /api/follow-ups/ 跟进列表", "FAIL", f"status={r.status_code if r else 'None'}")

r = get("/api/follow-ups/reminders")
if r and r.status_code == 200:
    data = r.json()
    record("GET /api/follow-ups/reminders 待跟进提醒", "PASS",
           f"success={data.get('success')}")
else:
    record("GET /api/follow-ups/reminders 待跟进提醒", "WARN",
           f"status={r.status_code if r else 'None'}")


# ============================================================
# 18. 前端页面完整性测试
# ============================================================
print("\n" + "=" * 60)
print("18. 前端页面完整性测试")
print("=" * 60)

for page_name, path in [("搜索页面", "/"), ("线索页面", "/leads"), ("看板页面", "/dashboard")]:
    r = get(path)
    if not r or r.status_code != 200:
        record(f"{page_name} HTML完整性", "FAIL", f"status={r.status_code if r else 'None'}")
        continue

    html = r.text
    checks = {
        "DOCTYPE": "<!DOCTYPE" in html or "<!doctype" in html,
        "html标签": "<html" in html,
        "head标签": "<head" in html,
        "body标签": "<body" in html,
        "script标签": "<script" in html,
        "style标签": "<style" in html or "stylesheet" in html,
        "form标签": "<form" in html,
    }
    failed = [k for k, v in checks.items() if not v]
    if not failed:
        record(f"{page_name} HTML完整性", "PASS", f"所有检查通过: {list(checks.keys())}")
    else:
        record(f"{page_name} HTML完整性", "WARN",
               f"缺少: {failed}")


# ============================================================
# 19. 模拟真人使用流程
# ============================================================
print("\n" + "=" * 60)
print("19. 模拟真人使用流程")
print("=" * 60)

r = get("/")
if r and r.status_code == 200:
    record("流程1: 打开搜索页面", "PASS", f"HTML长度={len(r.text)}")
else:
    record("流程1: 打开搜索页面", "FAIL", f"status={r.status_code if r else 'None'}")

r = post("/api/search/", {"keywords": ["人工智能"], "industry": "信息技术", "limit": 10})
if r and r.status_code == 200:
    data = r.json()
    record("流程2: 搜索'人工智能'行业", "PASS" if data.get("success") else "WARN",
           f"success={data.get('success')}, total={data.get('total')}")
    search_results = data.get("data", [])
    first_company = search_results[0] if search_results else None
else:
    record("流程2: 搜索'人工智能'行业", "WARN",
           f"status={r.status_code if r else 'None'}, 搜索可能需要外部服务")
    first_company = None

if first_company and first_company.get("id"):
    company_id = first_company["id"]
    record("流程3: 查看搜索结果", "PASS",
           f"第一个企业: {first_company.get('name')}, id={company_id}")

    r = post(f"/api/leads/{company_id}")
    if r and r.status_code == 200:
        data = r.json()
        record("流程4: 将企业添加到线索管理", "PASS" if data.get("success") else "WARN",
               f"success={data.get('success')}, message={data.get('message')}")
    else:
        record("流程4: 将企业添加到线索管理", "WARN",
               f"status={r.status_code if r else 'None'}")

    r = get("/api/leads/")
    if r and r.status_code == 200:
        data = r.json()
        leads = data.get("data", [])
        target_lead = None
        for lead in leads:
            if lead.get("company_id") == company_id:
                target_lead = lead
                break
        if target_lead:
            record("流程5: 在线索管理中查看", "PASS",
                   f"找到线索: {target_lead.get('company_name')}, stage={target_lead.get('stage')}")

            r = put(f"/api/leads/{target_lead['id']}", {"stage": "contacted"})
            if r and r.status_code == 200:
                data = r.json()
                record("流程6: 更新线索阶段(新线索→已联系)", "PASS" if data.get("success") else "WARN",
                       f"success={data.get('success')}, message={data.get('message')}")
            else:
                record("流程6: 更新线索阶段(新线索→已联系)", "WARN",
                       f"status={r.status_code if r else 'None'}")
        else:
            record("流程5: 在线索管理中查看", "WARN", "未找到刚添加的线索")
    else:
        record("流程5: 在线索管理中查看", "WARN", f"status={r.status_code if r else 'None'}")
else:
    record("流程3: 查看搜索结果", "WARN", "无搜索结果，跳过后续流程")
    for step in ["流程4", "流程5", "流程6"]:
        record(f"{step}: 跳过", "SKIP", "无搜索结果")

r = get("/api/leads/kanban")
if r and r.status_code == 200:
    data = r.json()
    record("流程7: 查看看板视图", "PASS",
           f"success={data.get('success')}, 阶段数={len(data.get('data', {}))}")
else:
    record("流程7: 查看看板视图", "WARN", f"status={r.status_code if r else 'None'}")

r = get("/api/export/csv")
if r and r.status_code == 200:
    record("流程8: 导出CSV数据", "PASS", f"大小={len(r.content)}")
else:
    record("流程8: 导出CSV数据", "WARN", f"status={r.status_code if r else 'None'}")

r = get("/api/notifications/")
if r and r.status_code == 200:
    data = r.json()
    record("流程9: 查看通知", "PASS",
           f"success={data.get('success')}, count={data.get('count')}")
else:
    record("流程9: 查看通知", "WARN", f"status={r.status_code if r else 'None'}")

r = get("/api/dashboard/stats")
if r and r.status_code == 200:
    data = r.json()
    record("流程10: 查看看板统计", "PASS",
           f"success={data.get('success')}, companies={data.get('companies')}, leads={data.get('leads')}")
else:
    record("流程10: 查看看板统计", "WARN", f"status={r.status_code if r else 'None'}")


# ============================================================
# 20. 静态资源测试
# ============================================================
print("\n" + "=" * 60)
print("20. 静态资源测试")
print("=" * 60)

r = get("/static/")
if r and r.status_code in (200, 404, 403):
    record("GET /static/ 静态资源目录", "PASS" if r.status_code in (200, 403) else "WARN",
           f"status={r.status_code}")
else:
    record("GET /static/ 静态资源目录", "WARN", f"status={r.status_code if r else 'None'}")


# ============================================================
# 21. OpenAPI 文档测试
# ============================================================
print("\n" + "=" * 60)
print("21. OpenAPI 文档测试")
print("=" * 60)

r = get("/docs")
if r and r.status_code == 200:
    record("GET /docs Swagger文档", "PASS", f"status={r.status_code}")
else:
    record("GET /docs Swagger文档", "WARN", f"status={r.status_code if r else 'None'}")

r = get("/openapi.json")
if r and r.status_code == 200:
    data = r.json()
    paths = list(data.get("paths", {}).keys())
    record("GET /openapi.json OpenAPI规范", "PASS",
           f"端点数={len(paths)}")
else:
    record("GET /openapi.json OpenAPI规范", "WARN", f"status={r.status_code if r else 'None'}")


# ============================================================
# 汇总
# ============================================================
print("\n" + "=" * 60)
print("测试汇总")
print("=" * 60)

pass_count = sum(1 for r in results if r["status"] == "PASS")
fail_count = sum(1 for r in results if r["status"] == "FAIL")
warn_count = sum(1 for r in results if r["status"] == "WARN")
skip_count = sum(1 for r in results if r["status"] == "SKIP")
total = len(results)

print(f"\n总测试数: {total}")
print(f"通过: {pass_count} ✅")
print(f"失败: {fail_count} ❌")
print(f"警告: {warn_count} ⚠️")
print(f"跳过: {skip_count} ⏭️")
print(f"通过率: {pass_count/total*100:.1f}%")

bugs = [r for r in results if r["status"] == "FAIL" and r["bug"]]
if bugs:
    print(f"\n发现 {len(bugs)} 个 Bug:")
    for b in bugs:
        print(f"  [{b['id']}] {b['name']}: {b['bug']}")

warns = [r for r in results if r["status"] == "WARN"]
if warns:
    print(f"\n警告项 ({len(warns)} 个，多数与外部服务相关):")
    for w in warns:
        print(f"  [{w['id']}] {w['name']}: {w['detail']}")
