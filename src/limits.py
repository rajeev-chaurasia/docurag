"""Limit how many questions each user can ask in a minute."""

import os
import time

import boto3

dynamodb = boto3.client("dynamodb")


def seconds_to_wait(user):
    """Count this question. Zero if it is allowed, or seconds until the next minute."""
    now = int(time.time())
    try:
        dynamodb.update_item(
            TableName=os.environ["LIMITS_TABLE"],
            Key={"user": {"S": user}, "minute": {"N": str(now // 60)}},
            UpdateExpression="ADD asked :one SET expires = :expires",
            ConditionExpression="attribute_not_exists(asked) OR asked < :limit",
            ExpressionAttributeValues={
                ":one": {"N": "1"},
                ":limit": {"N": os.environ["QUESTIONS_PER_MINUTE"]},
                ":expires": {"N": str(now + 3600)},
            },
        )
    except dynamodb.exceptions.ConditionalCheckFailedException:
        return 60 - now % 60
    return 0
