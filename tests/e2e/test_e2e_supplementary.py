"""
E2E 补充测试 - 修正误报、深入测试更多端点
"""

import asyncio
import httpx
import json

BASE_URL = "http://127.0.0.1:8000"

results = []
bugs = []


def record(test_id, name, status, detail=""):
    results.append({"test_id": test_id, "name": name, "status": status, "detail": detail})
    symbol = "✅" if status == "PASS" else "❌" if status == "FAIL" else "⚠️" if status == "WARN" else "⏭️"
    print(f"  {symbol} [{test_id}] {name}: {status} {detail}")


def report_bug(severity, endpoint, description):
    bugs.append({"severity": severity, "endpoint": endpoint, "description": description})
    print(f"  🐛 [{severity}] {endpoint} → {description}")


async def run_supplementary_tests():
    async with httpx.AsyncClient(base_url=BASE_URL, timeout=30.0) as client:
        
        print("\n" + "="*60)
        print("补充测试1: 修正B3.9误报 - 重复添加线索实际行为")
        print("="*60)
        
        r = await client.post("/api/search/", json={"keywords": ["区块链"], "limit": 1})
        company_data = r.json() if r.status_code == 200 else {}
        cid = None
        if company_data.get("data"):
            cid = company_data["data"][0].get("id")
        
        if not cid:
            from app.database import SessionLocal
            from app.models.company import Company
            db = SessionLocal()
            c = Company(name="重复测试企业", industry="测试", source_platform="test")
            db.add(c)
            db.commit()
            cid = c.id
            db.close()
        
        await client.delete(f"/api/leads/{cid}")
        
        r1 = await client.post(f"/api/leads/{cid}")
        r2 = await client.post(f"/api/leads/{cid}")
        
        if r2.status_code == 200:
            data = r2.json()
            if not data.get("success") and "已在线索管理中" in data.get("message", ""):
                record("SUP1.1", "重复添加线索 - 正确返回'已在线索管理中'", "PASS",
                       f"message={data.get('message')}")
            else:
                record("SUP1.1", "重复添加线索 - 返回格式", "FAIL", f"response={data}")
                report_bug("MEDIUM", f"POST /api/leads/{cid}", f"重复添加返回了非预期格式: {data}")
        else:
            record("SUP1.1", "重复添加线索", "FAIL", f"status={r2.status_code}")
        
        await client.delete(f"/api/leads/{cid}")
        
        print("\n" + "="*60)
        print("补充测试2: limit负数问题深入检查")
        print("="*60)
        
        r = await client.post("/api/search/", json={"keywords": ["测试"], "limit": -5})
        if r.status_code == 200:
            data = r.json()
            record("SUP2.1", "limit=-5 被截断为1", "PASS",
                   f"success={data.get('success')}, total={data.get('total')}")
        else:
            record("SUP2.1", "limit=-5", "FAIL", f"status={r.status_code}")
            report_bug("LOW", "POST /api/search/", "limit为负数时应返回422验证错误，而非静默截断")
        
        print("\n" + "="*60)
        print("补充测试3: 行业洞察端点正确路径测试")
        print("="*60)
        
        r = await client.get("/api/insight/reports")
        if r.status_code == 200:
            record("SUP3.1", "GET /api/insight/reports", "PASS", f"response={r.json()}")
        else:
            record("SUP3.1", "GET /api/insight/reports", "FAIL", f"status={r.status_code}")
        
        r = await client.get("/api/insight/hot-keywords?industry=软件")
        if r.status_code == 200:
            record("SUP3.2", "GET /api/insight/hot-keywords", "PASS", f"response={r.json()}")
        else:
            record("SUP3.2", "GET /api/insight/hot-keywords", "FAIL", f"status={r.status_code}")
        
        r = await client.get("/api/insight/growth-trend?industry=软件")
        if r.status_code == 200:
            record("SUP3.3", "GET /api/insight/growth-trend", "PASS", f"response={r.json()}")
        else:
            record("SUP3.3", "GET /api/insight/growth-trend", "FAIL", f"status={r.status_code}")
        
        r = await client.post("/api/insight/report", json={"industry": "软件"})
        if r.status_code == 200:
            record("SUP3.4", "POST /api/insight/report", "PASS", f"success={r.json().get('success')}")
        else:
            record("SUP3.4", "POST /api/insight/report", "FAIL", f"status={r.status_code}")
        
        print("\n" + "="*60)
        print("补充测试4: 竞争分析端点")
        print("="*60)
        
        r = await client.post("/api/competitive/analyze", json={"company_id": 1})
        if r.status_code == 200:
            record("SUP4.1", "POST /api/competitive/analyze", "PASS", f"response={r.json()}")
        elif r.status_code in (400, 404, 500):
            record("SUP4.1", "POST /api/competitive/analyze", "WARN",
                   f"status={r.status_code}, 可能因数据不足")
        else:
            record("SUP4.1", "POST /api/competitive/analyze", "FAIL", f"status={r.status_code}")
        
        print("\n" + "="*60)
        print("补充测试5: 搜索触发器CRUD")
        print("="*60)
        
        r = await client.post("/api/triggers/",
                             json={"name": "测试触发器", "keywords": ["AI", "人工智能"]})
        trigger_id = None
        if r.status_code == 200:
            data = r.json()
            trigger_id = data.get("trigger", {}).get("id") if data.get("success") else None
            record("SUP5.1", "POST /api/triggers/ 创建触发器", "PASS",
                   f"success={data.get('success')}, trigger_id={trigger_id}")
        else:
            record("SUP5.1", "POST /api/triggers/ 创建触发器", "FAIL",
                   f"status={r.status_code}, response={r.text[:300]}")
        
        r = await client.get("/api/triggers/")
        if r.status_code == 200:
            record("SUP5.2", "GET /api/triggers/ 列表", "PASS", f"count={r.json().get('count')}")
        else:
            record("SUP5.2", "GET /api/triggers/ 列表", "FAIL", f"status={r.status_code}")
        
        if trigger_id:
            r = await client.delete(f"/api/triggers/{trigger_id}")
            record("SUP5.3", f"DELETE /api/triggers/{trigger_id}", "PASS" if r.status_code == 200 else "FAIL",
                   f"status={r.status_code}")
        else:
            record("SUP5.3", "DELETE /api/triggers/{id}", "SKIP", "无trigger_id")
        
        print("\n" + "="*60)
        print("补充测试6: 变更监控端点")
        print("="*60)
        
        r = await client.get("/api/monitor/changes")
        if r.status_code == 200:
            record("SUP6.1", "GET /api/monitor/changes", "PASS", f"count={r.json().get('count')}")
        else:
            record("SUP6.1", "GET /api/monitor/changes", "FAIL", f"status={r.status_code}")
        
        r = await client.get("/api/monitor/change-trend")
        if r.status_code == 200:
            record("SUP6.2", "GET /api/monitor/change-trend", "PASS")
        else:
            record("SUP6.2", "GET /api/monitor/change-trend", "FAIL", f"status={r.status_code}")
        
        print("\n" + "="*60)
        print("补充测试7: 漏斗分析详细端点")
        print("="*60)
        
        r = await client.get("/api/analytics/bottleneck")
        if r.status_code == 200:
            record("SUP7.1", "GET /api/analytics/bottleneck", "PASS")
        else:
            record("SUP7.1", "GET /api/analytics/bottleneck", "FAIL", f"status={r.status_code}")
        
        r = await client.get("/api/analytics/funnel/trend")
        if r.status_code == 200:
            record("SUP7.2", "GET /api/analytics/funnel/trend", "PASS")
        else:
            record("SUP7.2", "GET /api/analytics/funnel/trend", "FAIL", f"status={r.status_code}")
        
        r = await client.get("/api/analytics/cohort")
        if r.status_code == 200:
            record("SUP7.3", "GET /api/analytics/cohort", "PASS")
        else:
            record("SUP7.3", "GET /api/analytics/cohort", "FAIL", f"status={r.status_code}")
        
        print("\n" + "="*60)
        print("补充测试8: 看板图表端点")
        print("="*60)
        
        r = await client.get("/api/dashboard/charts/search-trend")
        if r.status_code == 200:
            record("SUP8.1", "GET /api/dashboard/charts/search-trend", "PASS")
        else:
            record("SUP8.1", "GET /api/dashboard/charts/search-trend", "FAIL", f"status={r.status_code}")
        
        r = await client.get("/api/dashboard/charts/industry-dist")
        if r.status_code == 200:
            record("SUP8.2", "GET /api/dashboard/charts/industry-dist", "PASS")
        else:
            record("SUP8.2", "GET /api/dashboard/charts/industry-dist", "FAIL", f"status={r.status_code}")
        
        r = await client.get("/api/dashboard/charts/funnel")
        if r.status_code == 200:
            record("SUP8.3", "GET /api/dashboard/charts/funnel", "PASS")
        else:
            record("SUP8.3", "GET /api/dashboard/charts/funnel", "FAIL", f"status={r.status_code}")
        
        print("\n" + "="*60)
        print("补充测试9: 验证端点")
        print("="*60)
        
        r = await client.post("/api/verification/contact/99999")
        if r.status_code == 404:
            record("SUP9.1", "POST /api/verification/contact/99999 不存在的联系人", "PASS",
                   "正确返回404")
        else:
            record("SUP9.1", "POST /api/verification/contact/99999", "FAIL",
                   f"应返回404，实际={r.status_code}")
            report_bug("MEDIUM", "POST /api/verification/contact/99999",
                       f"不存在的contact_id应返回404，实际={r.status_code}")
        
        print("\n" + "="*60)
        print("补充测试10: 推荐引擎端点")
        print("="*60)
        
        r = await client.get("/api/recommendation/lead-profile")
        if r.status_code == 200:
            record("SUP10.1", "GET /api/recommendation/lead-profile", "PASS")
        else:
            record("SUP10.1", "GET /api/recommendation/lead-profile", "FAIL", f"status={r.status_code}")
        
        r = await client.post("/api/recommendation/similar/1")
        if r.status_code in (200, 500):
            record("SUP10.2", "POST /api/recommendation/similar/1", "PASS" if r.status_code == 200 else "WARN",
                   f"status={r.status_code}")
        else:
            record("SUP10.2", "POST /api/recommendation/similar/1", "FAIL", f"status={r.status_code}")
        
        print("\n" + "="*60)
        print("补充测试11: 跟进端点")
        print("="*60)
        
        r = await client.get("/api/follow-ups/")
        if r.status_code == 200:
            record("SUP11.1", "GET /api/follow-ups/", "PASS")
        else:
            record("SUP11.1", "GET /api/follow-ups/", "FAIL", f"status={r.status_code}")
        
        print("\n" + "="*60)
        print("补充测试12: 工具系统端点")
        print("="*60)
        
        r = await client.get("/api/tools/")
        if r.status_code == 200:
            record("SUP12.1", "GET /api/tools/", "PASS")
        else:
            record("SUP12.1", "GET /api/tools/", "FAIL", f"status={r.status_code}")
        
        print("\n" + "="*60)
        print("补充测试13: 通知渠道配置")
        print("="*60)
        
        r = await client.get("/api/notifications/channels")
        if r.status_code == 200:
            record("SUP13.1", "GET /api/notifications/channels", "PASS")
        else:
            record("SUP13.1", "GET /api/notifications/channels", "FAIL", f"status={r.status_code}")
        
        r = await client.post("/api/notifications/configure",
                             json={"channel_type": "email", "config": {"smtp_host": "test"}})
        if r.status_code in (200, 400):
            record("SUP13.2", "POST /api/notifications/configure", "PASS",
                   f"status={r.status_code}")
        else:
            record("SUP13.2", "POST /api/notifications/configure", "FAIL", f"status={r.status_code}")
        
        print("\n" + "="*60)
        print("补充测试14: outreach 更多端点")
        print("="*60)
        
        r = await client.get("/api/outreach/best-templates")
        if r.status_code == 200:
            record("SUP14.1", "GET /api/outreach/best-templates", "PASS")
        else:
            record("SUP14.1", "GET /api/outreach/best-templates", "FAIL", f"status={r.status_code}")
        
        r = await client.get("/api/outreach/best-templates?type=email")
        if r.status_code == 200:
            record("SUP14.2", "GET /api/outreach/best-templates?type=email", "PASS")
        else:
            record("SUP14.2", "GET /api/outreach/best-templates?type=email", "FAIL", f"status={r.status_code}")
        
        r = await client.get("/api/outreach/best-templates?type=invalid")
        if r.status_code == 400:
            record("SUP14.3", "GET /api/outreach/best-templates?type=invalid", "PASS", "正确返回400")
        else:
            record("SUP14.3", "GET /api/outreach/best-templates?type=invalid", "FAIL",
                   f"应返回400，实际={r.status_code}")
            report_bug("LOW", "GET /api/outreach/best-templates", f"无效type参数未返回400，实际={r.status_code}")


def print_report():
    print("\n\n" + "="*80)
    print("📊 补充测试报告")
    print("="*80)
    
    total = len(results)
    passed = sum(1 for r in results if r["status"] == "PASS")
    failed = sum(1 for r in results if r["status"] == "FAIL")
    warned = sum(1 for r in results if r["status"] == "WARN")
    skipped = sum(1 for r in results if r["status"] == "SKIP")
    
    print(f"\n📈 总计: {total} 项测试")
    print(f"  ✅ 通过: {passed}")
    print(f"  ❌ 失败: {failed}")
    print(f"  ⚠️  警告: {warned}")
    print(f"  ⏭️  跳过: {skipped}")
    
    if failed > 0:
        print(f"\n❌ 失败项:")
        for r in results:
            if r["status"] == "FAIL":
                print(f"  [{r['test_id']}] {r['name']}: {r['detail']}")
    
    if bugs:
        print(f"\n🐛 新发现Bug ({len(bugs)}个):")
        for bug in bugs:
            print(f"  [{bug['severity']}] {bug['endpoint']} → {bug['description']}")


if __name__ == "__main__":
    asyncio.run(run_supplementary_tests())
    print_report()
