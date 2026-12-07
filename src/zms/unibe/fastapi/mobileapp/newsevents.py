from datetime import date
from uuid import UUID

from anytree import Node, RenderTree
from anytree.exporter import DictExporter, JsonExporter
from devtools import debug
from fastapi import APIRouter, Query
from fastapi_cache.decorator import cache
from sqlmodel import desc, func, not_, or_, select

from ...agenda.sqlmodels.StatusMessages import StatusMessage
from ...fastapi.meta import Tags
from ...foundation.sqlmodels.ZMSSite import ZMSSite
from ...foundation.sqlmodels.ZMSLangDict import ZMSLangDict
from ...helpers import flatten_to_str_list, local_timezone, normalize_split_by
from ...mobileapp.schemas import NewsEventsSchema as schema
from ...mobileapp.sqlmodels.NewsEvents import NewsEvents
from ...utils.dependencies import SessionDependency
from ...utils.enums import Locale, SiteType
from ...utils.zms2sql.getters import get_attr_by_lang, strip_cmstest

router = APIRouter(tags=[Tags.mobile])


@router.get("/news", summary="News", response_model=schema.NewsResponse,
            description='News from portal at <a href="https://www.unibe.ch" target="_blank">unibe.ch</a> '
                        'and faculties at <a href="https://www.unibe.ch/fakultaeteninstitute" '
                        'target="_blank">unibe.ch/fakultaeteninstitute</a>')
@cache(expire=600)
def get_news(
        session: SessionDependency,
        lang: Locale = Locale.de,
        sections: list[UUID] | None = Query(None, description='Filter by sections'),
        date_after: date | None = Query(None, description='Filter by date after'),
        categories: list[str] | None = Query(None, description='Filter by categories'),
        offset: int = 0,
        limit: int = 20):

    data = []

    topics = get_attr_by_lang(lang,
                              de=NewsEvents.topics_de,
                              en=NewsEvents.topics_en,
                              fr=NewsEvents.topics_fr)

    statement = (select(NewsEvents, ZMSSite).join(ZMSSite).
                 where(NewsEvents.type == 'news').
                 where(get_attr_by_lang(lang,
                                        de=NewsEvents.active_de,
                                        en=NewsEvents.active_en,
                                        fr=NewsEvents.active_fr)).
                 where(date_after is None and True or (NewsEvents.lastmod_dt_de > local_timezone(date_after))).
                 where(not_(ZMSSite.path.contains('/arbeitgeberin'))).
                 where(not_(ZMSSite.path.contains('/images'))).
                 where(not_(ZMSSite.path.contains('/jahresberichte'))).
                 where(not_(ZMSSite.path.contains('/uniapp'))).
                 where(not_(ZMSSite.path.contains('/uniintern'))).
                 where(not_(ZMSSite.path.contains('/uniaktuell'))).
                 where(not_(ZMSSite.path.contains('/uni_aktuell'))).
                 where(not_(ZMSSite.path.contains('/zms_schulung'))).
                 where(not_(NewsEvents.path.contains('/uniintern'))).
                 where(not_(NewsEvents.path.contains('/trashcan'))).
                 where(or_(sections is None and True or (NewsEvents.site_uuid == section for section in sections))).
                 order_by(NewsEvents.level).
                 order_by(NewsEvents.sort_id_parent).
                 order_by(NewsEvents.sort_id).
                 order_by(ZMSSite.type)
                 )

    if categories:
        results = session.exec(statement.where(topics.overlap(categories)).offset(offset).limit(limit))
        total = session.exec(statement.where(topics.overlap(categories)))
    else:
        results = session.exec(statement.offset(offset).limit(limit))
        total = session.exec(statement)

    for res in results.all():
        section = schema.Section(
            type=res.ZMSSite.type,
            title=get_attr_by_lang(lang,
                                   de=res.ZMSSite.title_de,
                                   en=res.ZMSSite.title_en,
                                   fr=res.ZMSSite.title_fr),
            domain=f'https://{strip_cmstest(res.ZMSSite.domain)}',
            path=res.ZMSSite.path,
            categories=None,
            uuid=res.ZMSSite.uuid
        )

        categories = get_attr_by_lang(lang,
                                      de=res.NewsEvents.topics_de,
                                      en=res.NewsEvents.topics_en,
                                      fr=res.NewsEvents.topics_fr)

        data.append(schema.News.model_validate({
            'date': local_timezone(get_attr_by_lang(lang,
                                                    de=res.NewsEvents.lastmod_dt_de,
                                                    en=res.NewsEvents.lastmod_dt_en,
                                                    fr=res.NewsEvents.lastmod_dt_fr)),
            'title': get_attr_by_lang(lang,
                                      de=res.NewsEvents.title_de,
                                      en=res.NewsEvents.title_en,
                                      fr=res.NewsEvents.title_fr),
            'url': get_attr_by_lang(lang,
                                    de=res.NewsEvents.url_de,
                                    en=res.NewsEvents.url_en,
                                    fr=res.NewsEvents.url_fr),
            'infos': get_attr_by_lang(lang,
                                      de=res.NewsEvents.infos_de,
                                      en=res.NewsEvents.infos_en,
                                      fr=res.NewsEvents.infos_fr),
            'categories': categories,
            'topics': ', '.join(categories) if categories is not None else None,
            'image': get_attr_by_lang(lang,
                                      de=res.NewsEvents.image_de,
                                      en=res.NewsEvents.image_en,
                                      fr=res.NewsEvents.image_fr),
            'section': section,
            'dataSource': res.NewsEvents.path,
            'dataLevel': res.NewsEvents.level,
            'dataSort': res.NewsEvents.sort_id,
            'dataSortParent': res.NewsEvents.sort_id_parent,
            'dataUuid': res.NewsEvents.uuid,
        }))

    return {
        'offset': offset,
        'limit': limit,
        'total': len(total.all()),
        'data': data
    }


def fetch_events(session, 
                 lang,
                 sections,
                 start_after,
                 end_before,
                 categories,
                 include_past,
                 offset,
                 limit):

    topics = get_attr_by_lang(lang,
                              de=NewsEvents.topics_de,
                              en=NewsEvents.topics_en,
                              fr=NewsEvents.topics_fr)

    statement = (select(NewsEvents, ZMSSite).join(ZMSSite).
                 where(NewsEvents.type == 'event').
                 where(get_attr_by_lang(lang,
                                        de=NewsEvents.active_de,
                                        en=NewsEvents.active_en,
                                        fr=NewsEvents.active_fr)).
                 where(start_after is None and True or (NewsEvents.start_dt > local_timezone(start_after))).
                 where(end_before is None and True or (NewsEvents.end_dt < local_timezone(end_before))).
                 where(include_past and True or (NewsEvents.end_dt > local_timezone())).
                 where(not_(ZMSSite.path.contains('/arbeitgeberin'))).
                 where(not_(ZMSSite.path.contains('/images'))).
                 where(not_(ZMSSite.path.contains('/jahresberichte'))).
                 where(not_(ZMSSite.path.contains('/uniapp'))).
                 where(not_(ZMSSite.path.contains('/uniintern'))).
                 where(not_(ZMSSite.path.contains('/uniaktuell'))).
                 where(not_(ZMSSite.path.contains('/uni_aktuell'))).
                 where(not_(ZMSSite.path.contains('/zms_schulung'))).
                 where(not_(NewsEvents.path.contains('/uniintern'))).
                 where(not_(NewsEvents.path.contains('/trashcan'))).
                 where(or_(sections is None and True or (NewsEvents.site_uuid == section for section in sections))).
                 order_by(NewsEvents.start_dt).
                 order_by(ZMSSite.type)
                 )

    if categories:
        results = session.exec(statement.where(topics.overlap(categories)).offset(offset).limit(limit))
        total = session.exec(statement.where(topics.overlap(categories)))
    else:
        results = session.exec(statement.offset(offset).limit(limit))
        total = session.exec(statement)

    return results.all(), total.all()


@router.get("/events", summary='Events', response_model=schema.EventResponse,
            description='Events from portal at <a href="https://www.unibe.ch" target="_blank">unibe.ch</a> '
                        'and faculties at <a href="https://www.unibe.ch/fakultaeteninstitute" '
                        'target="_blank">unibe.ch/fakultaeteninstitute</a> as well as '
                        '<a href="https://agenda.unibe.ch" target="_blank">agenda.unibe.ch</a> and '
                        '<a href="https://agenda.ub.unibe.ch" target="_blank">agenda.ub.unibe.ch</a>')
@cache(expire=600)
def get_events(
        session: SessionDependency,
        lang: Locale = Locale.de,
        sections: list[UUID] | None = Query(None, description='Filter by sections'),
        start_after: date | None = Query(None, description='Filter by start after'),
        end_before: date | None = Query(None, description='Filter by end before'),
        categories: list[str] | None = Query(None, description='Filter by categories'),
        include_past: bool = Query(False, description='Include past events'),
        offset: int = 0,
        limit: int = 20):

    data = []
    results, total = fetch_events(
        session, lang, sections, start_after, end_before, categories, include_past, offset, limit
    )

    for res in results:
        section = schema.Section(
            type=res.ZMSSite.type,
            title=get_attr_by_lang(lang,
                                   de=res.ZMSSite.title_de,
                                   en=res.ZMSSite.title_en,
                                   fr=res.ZMSSite.title_fr),
            domain=f'https://{strip_cmstest(res.ZMSSite.domain)}',
            path=res.ZMSSite.path,
            categories=None,
            uuid=res.ZMSSite.uuid
        )

        data_source = res.NewsEvents.path
        data_level = res.NewsEvents.level
        data_uuid = res.NewsEvents.uuid

        if res.NewsEvents.path == 'agenda_portal':
            data_source = 'https://agenda.unibe.ch/agenda.json'
            section.type = 'Agenda Portal'
            data_uuid = None
        elif res.NewsEvents.path == 'agenda_library':
            data_source = f'https://agenda.ub.unibe.ch/{lang}/api/event'
            section.type = 'Agenda Library'
            data_uuid = None

        categories = get_attr_by_lang(lang,
                                      de=res.NewsEvents.topics_de,
                                      en=res.NewsEvents.topics_en,
                                      fr=res.NewsEvents.topics_fr)

        data.append(schema.Event.model_validate({
            'start': local_timezone(res.NewsEvents.start_dt),
            'end': local_timezone(res.NewsEvents.end_dt),
            'title': get_attr_by_lang(lang,
                                      de=res.NewsEvents.title_de,
                                      en=res.NewsEvents.title_en,
                                      fr=res.NewsEvents.title_fr),
            'location': get_attr_by_lang(lang,
                                         de=res.NewsEvents.location_de,
                                         en=res.NewsEvents.location_en,
                                         fr=res.NewsEvents.location_fr),
            'url': get_attr_by_lang(lang,
                                    de=res.NewsEvents.url_de,
                                    en=res.NewsEvents.url_en,
                                    fr=res.NewsEvents.url_fr),
            'infos': get_attr_by_lang(lang,
                                      de=res.NewsEvents.infos_de,
                                      en=res.NewsEvents.infos_en,
                                      fr=res.NewsEvents.infos_fr),
            'categories': categories,
            'topics': ', '.join(categories) if categories is not None else None,
            'image': get_attr_by_lang(lang,
                                      de=res.NewsEvents.image_de,
                                      en=res.NewsEvents.image_en,
                                      fr=res.NewsEvents.image_fr),
            'section': section,
            'dataSource': data_source,
            'dataLevel': data_level,
            'dataUuid': data_uuid,
        }))

    return {
        'offset': offset,
        'limit': limit,
        'total': len(total),
        'data': data
    }


def get_sections_tree(data, lang):

    root = Node(UUID('urn:uuid:2780d477-f517-49bb-a0f4-c46b56eeaab2'),
                title='UniBE',
                path='/unibe/content',
                uuid=UUID('urn:uuid:2780d477-f517-49bb-a0f4-c46b56eeaab2'))
    nodes = {}

    # set nodes with parent == root
    for i, obj in enumerate(data):
        if obj.parent_uuid == UUID('urn:uuid:2780d477-f517-49bb-a0f4-c46b56eeaab2') and \
                obj.uuid != UUID('urn:uuid:2780d477-f517-49bb-a0f4-c46b56eeaab2'):
            nodes[obj.uuid] = Node(obj.uuid, parent=root,
                                   domain=strip_cmstest(obj.domain),
                                   title=get_attr_by_lang(lang,
                                                          de=obj.title_de,
                                                          en=obj.title_en,
                                                          fr=obj.title_fr),
                                   type=obj.type,
                                   path=obj.path,  # Beware: 'path' is a reserved attribute of anytree
                                   uuid=obj.uuid)

    # set nodes with parent != root
    for i, obj in enumerate(data):
        if obj.parent_uuid != UUID('urn:uuid:2780d477-f517-49bb-a0f4-c46b56eeaab2') and \
                obj.uuid != UUID('urn:uuid:2780d477-f517-49bb-a0f4-c46b56eeaab2'):
            nodes[obj.uuid] = Node(obj.uuid,
                                   domain=strip_cmstest(obj.domain),
                                   title=get_attr_by_lang(lang,
                                                          de=obj.title_de,
                                                          en=obj.title_en,
                                                          fr=obj.title_fr),
                                   type=obj.type,
                                   path=obj.path,  # Beware: 'path' is a reserved attribute of anytree
                                   uuid=obj.uuid)

    # set parent nodes - Prerequisite: order_by(ZMSSite.level) to process in hierarchy
    for i, obj in enumerate(data):
        if obj.parent_uuid in nodes.keys():
            nodes[obj.uuid] = Node(obj.uuid, parent=nodes[obj.parent_uuid],
                                   domain=strip_cmstest(obj.domain),
                                   title=get_attr_by_lang(lang,
                                                          de=obj.title_de,
                                                          en=obj.title_en,
                                                          fr=obj.title_fr),
                                   type=obj.type,
                                   path=obj.path,  # Beware: 'path' is a reserved attribute of anytree
                                   uuid=obj.uuid)
        elif obj.parent_uuid != UUID('urn:uuid:2780d477-f517-49bb-a0f4-c46b56eeaab2'):
            debug(obj.parent_uuid, obj.uuid)

    # for pre, fill, node in RenderTree(root):
    #     print("%s%s" % (pre, node.title))
    #     pass
    # 
    # jsonexporter = JsonExporter(indent=2, sort_keys=True, ensure_ascii=False)
    # print(jsonexporter.export(root))

    dictexporter = DictExporter(attriter=lambda attrs: [(k, v) for k, v in attrs if k != "name"])

    return dictexporter.export(root)


@router.get("/sections", summary='Sections to filter News and Events')
@cache(expire=600)
def get_sections(
        session: SessionDependency,
        lang: Locale = Locale.de,
        tree: bool = False,
        domain: str | None | None = Query(None, description='Filter by substring of domain'),
        sections: list[UUID] | None = Query(None, description='Filter by UUID of sections'),
        category_unfold: bool = False,
        types: list[SiteType] = Query([SiteType.Fakultaet.value,
                                       SiteType.Departement.value,
                                       SiteType.Institut.value,
                                       SiteType.Library.value,
                                       SiteType.Unisport.value]),
        offset: int = 0,
        limit: int = 20):

    data = []

    topics = get_attr_by_lang(lang,
                              de=NewsEvents.topics_de,
                              en=NewsEvents.topics_en,
                              fr=NewsEvents.topics_fr)
    # unfold ARRAY of topics
    categories = func.unnest(topics)

    statement = (select(NewsEvents.site_uuid, ZMSSite).join(ZMSSite).
                 where(get_attr_by_lang(lang,
                                        de=ZMSSite.active_de,
                                        en=ZMSSite.active_en,
                                        fr=ZMSSite.active_fr)).
                 where(ZMSSite.type.in_(types + ['', 'Home'])).
                 where(not_(ZMSSite.path.contains('/arbeitgeberin'))).
                 where(not_(ZMSSite.path.contains('/images'))).
                 where(not_(ZMSSite.path.contains('/jahresberichte'))).
                 where(not_(ZMSSite.path.contains('/uniapp'))).
                 where(not_(ZMSSite.path.contains('/uniintern'))).
                 where(not_(ZMSSite.path.contains('/uniaktuell'))).
                 where(not_(ZMSSite.path.contains('/uni_aktuell'))).
                 where(not_(ZMSSite.path.contains('/zms_schulung'))).
                 where(not_(NewsEvents.path.contains('/uniintern'))).
                 where(not_(NewsEvents.path.contains('/trashcan'))).
                 where(or_(sections is None and True or (ZMSSite.uuid == section for section in sections))).
                 where(ZMSSite.domain.like(f'%{domain}%') if domain else True).
                 group_by(NewsEvents.site_uuid,
                          ZMSSite.title_de,
                          ZMSSite.title_en,
                          ZMSSite.title_fr,
                          ZMSSite.domain,
                          ZMSSite.type,
                          ZMSSite.uuid).
                 order_by(get_attr_by_lang(lang,
                                           de=ZMSSite.title_de,
                                           en=ZMSSite.title_en,
                                           fr=ZMSSite.title_fr)),
                 select(ZMSSite).
                 where(get_attr_by_lang(lang,
                                        de=ZMSSite.active_de,
                                        en=ZMSSite.active_en,
                                        fr=ZMSSite.active_fr)).
                 where(get_attr_by_lang(lang,
                                        de=ZMSSite.title_de,
                                        en=ZMSSite.title_en,
                                        fr=ZMSSite.title_fr) != '').
                 where(ZMSSite.type.in_(types + ['', 'Home'])).
                 where(not_(ZMSSite.path.contains('/arbeitgeberin'))).
                 where(not_(ZMSSite.path.contains('/images'))).
                 where(not_(ZMSSite.path.contains('/jahresberichte'))).
                 where(not_(ZMSSite.path.contains('/uniapp'))).
                 where(not_(ZMSSite.path.contains('/uniintern'))).
                 where(not_(ZMSSite.path.contains('/uniaktuell'))).
                 where(not_(ZMSSite.path.contains('/uni_aktuell'))).
                 where(not_(ZMSSite.path.contains('/zms_schulung'))).
                 order_by(ZMSSite.level).
                 order_by(get_attr_by_lang(lang,
                                           de=ZMSSite.title_de,
                                           en=ZMSSite.title_en,
                                           fr=ZMSSite.title_fr)),
                 
                 select(NewsEvents.site_uuid, NewsEvents.type, categories, func.count()).join(ZMSSite).
                 group_by(NewsEvents.site_uuid).
                 group_by(NewsEvents.type).
                 group_by(categories).
                 where(get_attr_by_lang(lang,
                                        de=NewsEvents.active_de,
                                        en=NewsEvents.active_en,
                                        fr=NewsEvents.active_fr)).
                 where(NewsEvents.type.in_(['news', 'event'])).
                 where(not_(NewsEvents.path.contains('/uniintern'))).
                 where(not_(NewsEvents.path.contains('/trashcan'))).
                 order_by(desc(func.count()))
                 )

    if tree:
        results = session.exec(statement[1])
        return get_sections_tree(results.all(), lang)

    results = session.exec(statement[0].offset(offset).limit(limit))
    total = session.exec(statement[0])

    if category_unfold:
        results2 = session.exec(statement[2]).all()

    for res in results.all():
        newsevents_categories = []

        if category_unfold:
            for site_uuid, category_type, category_key, count in results2:
                if site_uuid == res.ZMSSite.uuid and count > 1:
                    newsevents_categories.append(schema.Category(
                        key=category_key,
                        type=category_type,
                        count=count,
                    ))
            # sort by count desc, then by name asc
            newsevents_categories.sort(key=lambda x: (-x.count, x.key.lower()))
        
        data.append(schema.Section.model_validate({
            'title': get_attr_by_lang(lang,
                                      de=res.ZMSSite.title_de,
                                      en=res.ZMSSite.title_en,
                                      fr=res.ZMSSite.title_fr),
            'domain': strip_cmstest(res.ZMSSite.domain),
            'type': res.ZMSSite.type,
            'path': res.ZMSSite.path,
            'categories': newsevents_categories,
            'uuid': res.ZMSSite.uuid,
        }))

    return {
        'offset': offset,
        'limit': limit,
        'total': len(total.all()),
        'data': data
    }


@router.get("/categories", summary='Categories to filter News and Events')
@cache(expire=600)
def get_categories(
        session: SessionDependency,
        lang: Locale = Locale.de,
        offset: int = 0,
        limit: int = 20):

    topics = get_attr_by_lang(lang,
                              de=NewsEvents.topics_de,
                              en=NewsEvents.topics_en,
                              fr=NewsEvents.topics_fr)
    # unfold ARRAY of topics
    categories = func.unnest(topics)

    category_counts = (select(NewsEvents.type.label('category_type'),
                              categories.label('category_key'),
                              func.count().label('category_count')).
                       group_by(NewsEvents.type).
                       group_by(categories).
                       where(get_attr_by_lang(lang,
                                              de=NewsEvents.active_de,
                                              en=NewsEvents.active_en,
                                              fr=NewsEvents.active_fr)).
                       where(NewsEvents.type.in_(['news', 'event'])).
                       where(not_(NewsEvents.path.contains('/uniintern'))).
                       where(not_(NewsEvents.path.contains('/trashcan')))).subquery()
    statement = (select(category_counts.c.category_type,
                        category_counts.c.category_key,
                        category_counts.c.category_count).
                 order_by(desc(category_counts.c.category_count),
                          func.lower(category_counts.c.category_key),
                          category_counts.c.category_key,
                          category_counts.c.category_type),
                 )

    results = session.exec(statement[0].offset(offset).limit(limit))
    total = session.exec(statement[0])
    data = []
    data_total = 0

    for category_type, category_key, count in results.all():
        if count > 1:
            data.append(schema.Category.model_validate({
                'key': category_key,
                'type': category_type,
                'count': count,
            }))
    # sort by count desc, then by key asc
    data.sort(key=lambda x: (-x.count, x.key.lower()))
    
    for category_type, category_key, count in total.all():
        if count > 1:
            data_total += 1

    return {
        'offset': offset,
        'limit': limit,
        'total': data_total,
        'data': data
    }


@router.get('/labels', summary='Labels translated, mapped, and filtered by keyword')
def get_labels(
        session: SessionDependency,
        lang: Locale = Locale.de,
        keyword: str | None = Query(None, description='Filter by substring of keyword'),
        offset: int = 0,
        limit: int = 20):
    
    data = []
    statement = (select(ZMSLangDict).
                 where(or_(ZMSLangDict.key.
                           contains(keyword) if keyword else True, 
                    ZMSLangDict.key.  # see agenda-categories.json for conventions 
                           contains(f"ZMSAgenda.Category.{keyword.replace(' ', '_')}") if keyword else True)),
                 )

    results = session.exec(statement[0].offset(offset).limit(limit))
    total = session.exec(statement[0])

    for res in results.all():
        data.append(schema.Label.model_validate({
            'key': res.key,
            'value': get_attr_by_lang(lang,
                                      de=res.ger,
                                      en=res.eng,
                                      fr=res.fra) or '',
        }))
    
    return {
        'offset': offset,
        'limit': limit,
        'total': len(total.all()),
        'data': data
    }


@router.get("/statusmessages", summary='IT Status messages', response_model=schema.StatusMessageResponse,
            description='IT Status messages from '
                        '<a href="https://id.unibe.ch/statusmeldungen" target="_blank">id.unibe.ch/statusmeldungen</a>')
@cache(expire=600)
def get_statusmessages(
        session: SessionDependency,
        start_after: date | None = Query(None, description='Filter by start after'),
        end_before: date | None = Query(None, description='Filter by end before'),
        offset: int = 0,
        limit: int = 20):

    data = []

    statement = (select(StatusMessage).
                 where(start_after is None and True or (StatusMessage.begin > local_timezone(start_after))).
                 where(end_before is None and True or (StatusMessage.end < local_timezone(end_before))).
                 where(or_(StatusMessage.end > local_timezone(days_delta=-1),  # show resolved by yesterday
                           StatusMessage.end == local_timezone('1970-01-01T00:00:00'))).  # show open issues
                 order_by(StatusMessage.begin).
                 order_by(StatusMessage.end.desc())
                 )

    results = session.exec(statement.offset(offset).limit(limit))
    total = session.exec(statement)

    for res in results.all():
        
        section = schema.Section(
            type='IT Services Status',
            title='IT Services Status',
            domain='https://id.unibe.ch/statusmeldungen',
            path=None,
            categories=None,
            uuid=None
        )
        
        categories = flatten_to_str_list(normalize_split_by(res.type))
        
        data.append(schema.StatusMessage.model_validate({
            'title': res.subject,
            'start': local_timezone(res.begin),
            'end': local_timezone(res.end) > local_timezone('1970-01-01T00:00:00+00:00')
                   and local_timezone(res.end) or None,
            'infos': f'{res.description}\n\n{res.service} \n\n{res.info}',
            'categories': categories,
            'topics': ', '.join(categories) if categories is not None else None,
            'section': section,
            'dataSource': 'https://api.epc.unibe.ch/announcements/api/ServiceAnnouncements',
            'dataLevel': 1,
            'dataUuid': None
        }))

    return {
        'offset': offset,
        'limit': limit,
        'total': len(total.all()),
        'data': data
    }
