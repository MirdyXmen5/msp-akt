from pydantic import BaseModel, Field


class ActForm(BaseModel):
    name: str = Field(default="")
    inventory_number: str = Field(default="")
    unit: str = Field(default="")
    quantity: str = Field(default="")
    residual_price: str = Field(default="")
    sender_name: str = Field(default="")
    sender_position: str = Field(default="")
    receiver_name: str = Field(default="")
    receiver_position: str = Field(default="")
    note: str = Field(default="")


class AssistantRequest(BaseModel):
    query: str
