"""
GraphQL API 层
基于 Strawberry 的 GraphQL 接口，提供灵活的数据查询
"""
import strawberry
from strawberry.fastapi import GraphQLRouter
from typing import Optional
from loguru import logger


@strawberry.type
class CompanyType:
    id: int
    name: str
    unified_credit_code: Optional[str] = None
    industry: Optional[str] = None
    province: Optional[str] = None
    city: Optional[str] = None
    address: Optional[str] = None
    website: Optional[str] = None
    legal_person: Optional[str] = None
    registered_capital: Optional[str] = None
    status: Optional[str] = None
    establishment_date: Optional[str] = None
    phone: Optional[str] = None
    email: Optional[str] = None
    source_platform: Optional[str] = None


@strawberry.type
class ContactType:
    id: int
    company_id: int
    name: Optional[str] = None
    phone: Optional[str] = None
    email: Optional[str] = None
    title: Optional[str] = None
    is_verified: bool = False
    verification_score: int = 0


@strawberry.type
class SearchResult:
    companies: list[CompanyType]
    total: int
    page: int
    page_size: int


@strawberry.type
class DashboardStats:
    total_companies: int
    total_contacts: int
    verified_contacts: int
    total_searches: int
    recent_leads: int
    conversion_rate: float


@strawberry.input
class SearchInput:
    keywords: list[str]
    location: Optional[str] = None
    industry: Optional[str] = None
    platforms: Optional[list[str]] = None
    limit: int = 20


@strawberry.type
class Query:
    @strawberry.field
    async def companies(
        self,
        page: int = 1,
        page_size: int = 20,
        industry: Optional[str] = None,
        province: Optional[str] = None,
    ) -> SearchResult:
        from app.database import SessionLocal
        from app.models.company import Company
        db = SessionLocal()
        try:
            query = db.query(Company)
            if industry:
                query = query.filter(Company.industry == industry)
            if province:
                query = query.filter(Company.province == province)
            total = query.count()
            companies = query.offset((page - 1) * page_size).limit(page_size).all()
            return SearchResult(
                companies=[
                    CompanyType(
                        id=c.id,
                        name=c.name,
                        unified_credit_code=c.unified_credit_code,
                        industry=c.industry,
                        province=c.province,
                        city=c.city,
                        address=c.address,
                        website=c.website,
                        legal_person=c.legal_person,
                        registered_capital=c.registered_capital,
                        status=c.status,
                        establishment_date=str(c.establishment_date) if c.establishment_date else None,
                        phone=c.phone,
                        email=c.email,
                        source_platform=c.source_platform,
                    )
                    for c in companies
                ],
                total=total,
                page=page,
                page_size=page_size,
            )
        finally:
            db.close()

    @strawberry.field
    async def company(self, id: int) -> Optional[CompanyType]:
        from app.database import SessionLocal
        from app.models.company import Company
        db = SessionLocal()
        try:
            c = db.query(Company).filter(Company.id == id).first()
            if not c:
                return None
            return CompanyType(
                id=c.id, name=c.name,
                unified_credit_code=c.unified_credit_code,
                industry=c.industry, province=c.province, city=c.city,
                address=c.address, website=c.website, legal_person=c.legal_person,
                registered_capital=c.registered_capital, status=c.status,
                establishment_date=str(c.establishment_date) if c.establishment_date else None,
                phone=c.phone, email=c.email, source_platform=c.source_platform,
            )
        finally:
            db.close()

    @strawberry.field
    async def dashboard_stats(self) -> DashboardStats:
        from app.database import SessionLocal
        from app.models.company import Company
        from app.models.contact import Contact
        from app.models.search_history import SearchHistory
        from datetime import datetime, timedelta
        db = SessionLocal()
        try:
            total_companies = db.query(Company).count()
            total_contacts = db.query(Contact).count()
            verified_contacts = db.query(Contact).filter(Contact.is_verified == True).count()
            total_searches = db.query(SearchHistory).count()
            week_ago = datetime.utcnow() - timedelta(days=7)
            recent_leads = db.query(Company).filter(Company.created_at >= week_ago).count() if hasattr(Company, 'created_at') else 0
            conv_rate = (verified_contacts / total_contacts * 100) if total_contacts > 0 else 0
            return DashboardStats(
                total_companies=total_companies,
                total_contacts=total_contacts,
                verified_contacts=verified_contacts,
                total_searches=total_searches,
                recent_leads=recent_leads,
                conversion_rate=round(conv_rate, 1),
            )
        finally:
            db.close()


@strawberry.type
class Mutation:
    @strawberry.mutation
    async def trigger_search(self, input: SearchInput) -> str:
        from app.celery_app import async_search
        task = async_search.delay(
            keywords=input.keywords,
            location=input.location,
            industry=input.industry,
            platforms=input.platforms,
            limit=input.limit,
        )
        return task.id


schema = strawberry.Schema(query=Query, mutation=Mutation)
graphql_app = GraphQLRouter(schema)


def register_graphql(app):
    """注册 GraphQL 路由"""
    app.include_router(graphql_app, prefix="/graphql", tags=["GraphQL"])
    logger.info("GraphQL API 已注册: /graphql")
