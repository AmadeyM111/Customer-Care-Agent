import json
from uuid import UUID

from infrastructure.postgress_driver.src import db_repository
from app.schema.message import InputMessage
from app.schema.db import TaskSchema


def save_task(mess: InputMessage, meta:dict = None) -> TaskSchema:
    req_to_save = TaskSchema(
        in_message=mess,
        meta=json.dumps(meta) if meta else None,
        chat_id=str(mess.chat_id),
        message_id=str(mess.message_id),
    )
    task = db_repository.create(data=req_to_save)
    return task


def update_task(task_id:UUID, meta:dict = None):
    db_key = {"id": task_id}
    task = db_repository.retrieve(model=TaskSchema, key=db_key)
    data_update = task.meta if task.meta else {}
    for key, value in meta.items():
        data_update[key] = value
    data = TaskSchema(meta=data_update)
    db_repository.update(key=db_key, data=data)


def get_mess_ids(task_id: UUID) -> tuple[UUID, UUID]:
    key = {"id": task_id}
    task = db_repository.retrieve(model=TaskSchema, key=key)
    return task.chat_id, task.message_id


def get_task(task_id: UUID) -> TaskSchema:
    key = { "id": task_id}
    task = db_repository.retrieve(model=TaskSchema, key=key)
    return task

