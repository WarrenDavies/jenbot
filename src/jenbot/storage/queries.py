import sqlite3
from pydantic import BaseModel

from jenbot.schemas.queries import query_param_schemas


def get_recent_messages():

    query = """
        select role, content, message_id
        from (
            SELECT role, content, record_created_time, message_id
            FROM messages
            WHERE conversation_id = ?
            ORDER BY record_created_time DESC
            LIMIT ?
        ) as recent
        order by record_created_time asc
    """

    return query


def get_conversation_ids():

    query = """
        select 
            conversations.conversation_id, 
            coalesce(recent.latest_message_ts, conversations.record_created_time, 0) as latest_message_ts, 
            coalesce(recent.message_count, 0) as message_count,
            conversation_title
        from 
            conversations
        left join 
            (
                SELECT conversation_id, max(record_created_time) latest_message_ts, count(conversation_id) message_count
                FROM messages
                group by conversation_id
            ) as recent
            on
            conversations.conversation_id = recent.conversation_id
        order by latest_message_ts desc
    """

    return query


def get_conversation_artifacts():

    query = """
        select message_id, path
        from artifacts
        where conversation_id = ?
        order by record_created_time
    """

    return query


def rename_conversation():
    query = """
        update conversations
        set conversation_title = ?
        where conversation_id = ?;
    """

    return query