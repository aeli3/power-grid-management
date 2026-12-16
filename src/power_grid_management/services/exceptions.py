class ConsumerNotFoundError(Exception):
    def __init__(self, consumer_id: int) -> None:
        self.consumer_id = consumer_id
        super().__init__(f"Consumer {consumer_id} not found")
