"""Limit how many questions each user can ask in a minute, and everyone together in a day."""

import os
import time

import boto3

dynamodb = boto3.client("dynamodb")

DAY = 24 * 60


def seconds_to_wait(user):
    """Count this question. Zero if it is allowed, or seconds until the next one is."""
    now = int(time.time())
    if not count(user, now // 60, now + 3600, os.environ["QUESTIONS_PER_MINUTE"]):
        return 60 - now % 60
    today = now // 60 // DAY * DAY
    if not count("everyone", today, now + 2 * 60 * DAY, os.environ["QUESTIONS_PER_DAY"]):
        return (today + DAY) * 60 - now
    return 0


def count(user, minute, expires, limit):
    """Add one to what this user asked in the period starting at minute, unless it is full."""
    try:
        dynamodb.update_item(
            TableName=os.environ["LIMITS_TABLE"],
            Key={"user": {"S": user}, "minute": {"N": str(minute)}},
            UpdateExpression="ADD asked :one SET expires = :expires",
            ConditionExpression="attribute_not_exists(asked) OR asked < :limit",
            ExpressionAttributeValues={
                ":one": {"N": "1"},
                ":limit": {"N": limit},
                ":expires": {"N": str(expires)},
            },
        )
    except dynamodb.exceptions.ConditionalCheckFailedException:
        return False
    return True
