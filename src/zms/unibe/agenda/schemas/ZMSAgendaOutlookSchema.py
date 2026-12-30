import datetime as dt
import html

from Products.zms import standard
from bs4 import BeautifulSoup, NavigableString

from ...helpers import get_when, local_timezone, sanitize_html


def _get_a_tag(link: str):
    link = link.strip()
    if link and not link.startswith('http'):
        link = f'https://{link}'
    text = link.replace('https://', '').replace('http://', '')
    return f'<a href="{link}" target="_blank">{text}</a>'


class ZMSAgendaOutlookSchema:
    def mapping(self, event, attachments, account, locale):

        begin = local_timezone(event.start.dateTime)
        end = local_timezone(event.end.dateTime)

        if event.isAllDay:
            # Outlook sets the end date to midnight (00:00) of the next day
            # if all-day is set, which means there are no start/end times.
            # Therefore, we need to adjust it to get the actual end date.
            end = local_timezone(end, days_delta=-1)
        
        # extract the last hyperlink
        # -> check below if the link is the only content
        # -> render as a direct link without a modal overlay
        href = sanitize_html(event.body.content, 'href')
        
        # preview = (event.bodyPreview or '').strip()
        content = sanitize_html(event.body.content)

        # make all links open in a new tab
        soup = BeautifulSoup(content, 'html.parser')
        for a in soup.find_all('a'):
            a['target'] = '_blank'

        # extract tagline (aka Spitzmarke) to be displayed instead of categories
        extracted_parts = []
        collecting = False
        for element in soup.descendants:
            if not collecting:
                if isinstance(element, NavigableString) and 'SPITZMARKE:' in element:
                    prev = element.find_previous('hr')
                    if prev and prev.name == 'hr':
                        collecting = True
                        after_marker = element.split('SPITZMARKE:', 1)[1]
                        if after_marker.strip():
                            extracted_parts.append(after_marker)
                continue
            if collecting:
                if getattr(element, 'name', None) == 'hr':
                    break
                if isinstance(element, NavigableString):
                    extracted_parts.append(str(element))
        result = ' '.join(''.join(extracted_parts).split())
        if isinstance(result, str) and result:
            tagline = result
        else:
            tagline = None

        # remove editorial notes from rendering
        for tag in soup.find_all('blockquote'):
            tag.decompose()
        content = str(soup).strip()

        return {
            'eventId': event.id,
            'eventSource': account,
            'eventTitle': event.subject,
            'eventAttachments': attachments,
            'eventAllDay': event.isAllDay,

            'eventBeginDateTime': get_when(begin, 'iso', locale),
            'eventBeginDate': get_when(begin, 'date', locale),
            'eventBeginTime': get_when(begin, 'time', locale),
            'eventBeginDay': get_when(begin, 'day', locale),
            'eventBeginDayWeek': get_when(begin, 'weekday', locale),

            'eventEndDateTime': get_when(end, 'iso', locale),
            'eventEndDate': get_when(end, 'date', locale),
            'eventEndTime': get_when(end, 'time', locale),
            'eventEndDay': get_when(end, 'day', locale),
            'eventEndDayWeek': get_when(end, 'weekday', locale),

            'eventLocation': event.location.displayName,  # TODO: handle geo-coords and multiple locations...?!
            'eventInfos': content if not (content.startswith('<p><a href=') and content.endswith('</a></p>')) else '',
            'eventInfosPreview': None,  # preview,  -> removed due to leading editorial notes in <blockquote>
            'eventTagline': tagline,
            'eventCategories': event.categories,
            'eventImage': None,  # TODO: handle inline images - /event/body.content contains binary...?!
            'eventUrl': href if content.startswith('<p><a href=') and content.endswith('</a></p>') else None,
        }

    def mapping_attachment(self, attachment):
        return {
            'id': attachment.id,
            'contentId': attachment.content_id,  # TODO: needed to identify inline images by cid: to get bytes data...?!
            'contentType': attachment.content_type,
            'name': attachment.name,
            'size': attachment.size,
            "isInline": attachment.is_inline,
            'lastModifiedDateTime': attachment.last_modified_date_time,
            'fileExtension': attachment.content_type.split('/')[-1] if '/' in attachment.content_type else None,
            'fileSize': standard.getDataSizeStr(attachment.size),
        }
    
    @classmethod
    def from_surveyjs(cls, event):

        # we do not create events before today via form
        now = local_timezone().replace(microsecond=0)
        begin_date = event.event_begin_date
        is_allday = False
        recurrence = False
        recurrence_pattern = None
        recurrence_range = None

        if event.get('event_end_date'):
            end_date = event.event_end_date
        else:
            end_date = begin_date

        if event.get('event_begin_time'):
            begin_time = event.event_begin_time
        else:
            begin_time = dt.time.fromisoformat(now.strftime('%H:%M:%S'))

        if event.get('event_end_time'):
            end_time = event.event_end_time
        else:
            end_time = dt.time.fromisoformat(now.strftime('%H:%M:%S'))

        if 'allday' in event.get('event_duration', ''):
            is_allday = True
            begin_time = dt.time.fromisoformat('00:00:00')
            end_time = dt.time.fromisoformat('00:00:00')

        begin_datetime = local_timezone(dt.datetime.combine(begin_date, begin_time))
        end_datetime = local_timezone(dt.datetime.combine(end_date, end_time))

        if begin_datetime < now:
            begin_datetime = local_timezone(dt.datetime.combine(now.date(), begin_time))
            
        if end_datetime < begin_datetime:
            end_datetime = local_timezone(dt.datetime.combine(begin_datetime.date(), end_time))

        if end_datetime <= begin_datetime:
            end_datetime = local_timezone(end_datetime, days_delta=1)

        if event.get('event_categories'):
            if isinstance(event.event_categories, list):
                categories = event.event_categories.copy()
            else:
                categories = [event.event_categories]
            if 'other' in categories:
                categories.remove('other')
        else:
            categories = []

        if 'recurring' in event.get('event_duration', ''):
            recurrence = True
            
            # https://learn.microsoft.com/en-us/graph/api/resources/recurrencepattern?view=graph-rest-1.0
            recurrence_pattern = {'interval': event.get('event_recurrence_pattern_interval')}
            pattern_days_of_week = event.get('event_recurrence_pattern_daysOfWeek')
            if isinstance(pattern_days_of_week, str):
                pattern_days_of_week = [pattern_days_of_week]
            if event.get('event_recurrence_pattern_isWeekly'):
                recurrence_pattern['type'] = 'weekly'
                recurrence_pattern['daysOfWeek'] = pattern_days_of_week
                recurrence_pattern['firstDayOfWeek'] = 'monday'
            else:
                if event.get('event_recurrence_pattern_isDaysOfWeek'):
                    recurrence_pattern['type'] = 'relativeMonthly'
                    recurrence_pattern['daysOfWeek'] = pattern_days_of_week
                    recurrence_pattern['index'] = event.get('event_recurrence_pattern_indexInMonth')
                else:
                    recurrence_pattern['type'] = 'absoluteMonthly'
                    recurrence_pattern['dayOfMonth'] = event.get('event_recurrence_pattern_dayOfMonth')

            # https://learn.microsoft.com/en-us/graph/api/resources/recurrencerange?view=graph-rest-1.0
            recurrence_range = {'startDate': begin_datetime.strftime('%Y-%m-%d')}
            if event.get('event_recurrence_range_hasEndDate'):
                recurrence_range['type'] = 'endDate'
                range_end_date = event.get('event_recurrence_range_endDate')
                range_end_time = dt.time.fromisoformat('00:00:00')
                range_end_datetime = local_timezone(dt.datetime.combine(range_end_date, range_end_time))
                recurrence_range['endDate'] = range_end_datetime.strftime('%Y-%m-%d')
            else:
                recurrence_range['type'] = 'numbered'
                recurrence_range['numberOfOccurrences'] = event.get('event_recurrence_range_endCount')

        return {
            "showAs": "tentative",
            "subject": html.escape(event.event_title),
            "body": {
                "contentType": "HTML",
                "content": f"<blockquote style=\"margin-left:0.8ex; padding-left:1ex; border-left:3px solid rgb(200,200,200); color:rgb(102,102,102)\">"
                           f"KONTAKT: {html.escape(event.get('event_submitter_name', ''))}"
                    f"<br />{html.escape(event.get('event_submitter_email', ''))} {html.escape(event.get('event_submitter_phone', ''))}"
                    f"<hr />BEACHTE: {html.escape(event.get('event_submitter_hints', ''))}"
                    f"<hr />TURNUS: {html.escape(event.get('event_recurrence', ''))}"
                    f"<hr />SPITZMARKE: {html.escape(event.get('event_tagline', ''))}"
                    f"<hr /></blockquote><br />{html.escape(event.get('event_description', ''))} {_get_a_tag(html.escape(event.get('event_link', '')))}"
            },
            "isAllDay": is_allday,
            "start": {
                "dateTime": begin_datetime.strftime('%Y-%m-%dT%H:%M:%S'),
                "timeZone": "Europe/Berlin"
            },
            "end": {
                "dateTime": end_datetime.strftime('%Y-%m-%dT%H:%M:%S'),
                "timeZone": "Europe/Berlin"
            },
            "location": {
                "displayName": html.escape(event.event_location)
            },
            "categories": categories,
            "recurrence": {
                'pattern': recurrence_pattern,
                'range': recurrence_range,
            } if recurrence else None,
            # "attendees": [
            #     {
            #         "emailAddress": {
            #             "address": event.event_submitter_email,
            #             "name": event.event_submitter_name
            #         },
            #         "type": "optional"
            #     },
            # ],
            # => 403 {"error":{"code":"ErrorAccessDenied"}}
        }
