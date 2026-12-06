"""요청 기록 저장소. 배포 환경은 DynamoDB, 시험과 로컬 실행은 메모리."""


class DynamoStore:
    def __init__(self, table_name):
        import boto3

        self.table = boto3.resource("dynamodb").Table(table_name)

    def create(self, item):
        """처음 보는 request_id일 때만 기록한다 (조건부 쓰기). 이미 있으면 False."""
        try:
            self.table.put_item(Item=item, ConditionExpression="attribute_not_exists(request_id)")
            return True
        except self.table.meta.client.exceptions.ConditionalCheckFailedException:
            return False

    def finish(self, request_id, fields):
        names = {f"#k{i}": key for i, key in enumerate(fields)}
        values = {f":v{i}": value for i, value in enumerate(fields.values())}
        assignments = ", ".join(f"#k{i} = :v{i}" for i in range(len(fields)))
        self.table.update_item(
            Key={"request_id": request_id},
            UpdateExpression=f"SET {assignments}",
            ExpressionAttributeNames=names,
            ExpressionAttributeValues=values,
        )

    def get(self, request_id):
        # POST가 끝난 직후 조회하거나, 조건부 쓰기 실패 직후 기존 기록을 읽는다.
        return self.table.get_item(Key={"request_id": request_id}, ConsistentRead=True).get("Item")


class MemoryStore:
    def __init__(self):
        self.items = {}

    def create(self, item):
        if item["request_id"] in self.items:
            return False
        self.items[item["request_id"]] = dict(item)
        return True

    def finish(self, request_id, fields):
        self.items[request_id].update(fields)

    def get(self, request_id):
        item = self.items.get(request_id)
        return dict(item) if item else None
