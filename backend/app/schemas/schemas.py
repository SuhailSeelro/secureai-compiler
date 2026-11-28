from datetime import datetime
from typing import Literal, Optional
from pydantic import BaseModel, Field, model_validator, field_validator

Language = Literal["python", "cpp", "java", "minic"]
DEFAULT_NAMES = {"python": "main.py", "cpp": "main.cpp", "java": "Main.java", "minic": "main.mc"}
MAX_CODE = 200_000


class SourceFile(BaseModel):
    name: str = Field(min_length=1, max_length=64)
    content: str = Field(max_length=MAX_CODE)


class ExecuteRequest(BaseModel):
    language: Language
    files: Optional[list[SourceFile]] = None
    code: Optional[str] = Field(default=None, max_length=MAX_CODE)
    entry: Optional[str] = None
    stdin: str = Field(default="", max_length=100_000)
    project_id: Optional[int] = None

    @model_validator(mode="after")
    def resolve(self):
        if not self.files:
            if self.code is None:
                raise ValueError("Provide either 'files' or 'code'")
            self.files = [SourceFile(name=self.entry or DEFAULT_NAMES[self.language], content=self.code)]
        return self


class CodeRequest(BaseModel):
    language: Language
    code: str = Field(max_length=MAX_CODE)
    project_id: Optional[int] = None
    file_name: str = Field(default="", max_length=64)


class AIRequest(BaseModel):
    action: Literal["explain_code", "explain_error", "suggest_fix", "explain_security", "suggest_optimization", "generate_docs", "ask"]
    language: Language = "python"
    code: str = Field(default="", max_length=MAX_CODE)
    context: str = Field(default="", max_length=50_000)   # compiler error output or serialized findings
    question: str = Field(default="", max_length=4000)
    model: Optional[str] = None


class ProjectCreate(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    language: Language
    files: Optional[list[SourceFile]] = None

    @field_validator("name")
    @classmethod
    def strip(cls, v):
        v = v.strip()
        if not v:
            raise ValueError("Name must not be blank")
        return v


class ProjectUpdate(BaseModel):
    name: Optional[str] = Field(default=None, min_length=1, max_length=120)
    language: Optional[Language] = None
    files: Optional[list[SourceFile]] = None
    label: str = Field(default="", max_length=120)


class SettingsUpdate(BaseModel):
    ollama_endpoint: Optional[str] = Field(default=None, max_length=200)
    ollama_model: Optional[str] = Field(default=None, max_length=100)
    exec_timeout_seconds: Optional[int] = Field(default=None, ge=1, le=60)
    compile_timeout_seconds: Optional[int] = Field(default=None, ge=5, le=120)
    exec_memory_mb: Optional[int] = Field(default=None, ge=32, le=2048)
    python_path: Optional[str] = Field(default=None, max_length=300)
    gxx_path: Optional[str] = Field(default=None, max_length=300)
    javac_path: Optional[str] = Field(default=None, max_length=300)
    java_path: Optional[str] = Field(default=None, max_length=300)


class ReportRequest(BaseModel):
    language: Language
    code: str = Field(max_length=MAX_CODE)
    title: str = Field(default="Analysis report", max_length=120)
    file_name: str = Field(default="", max_length=64)
    sections: list[Literal["source", "pipeline", "security", "optimization"]] = ["source", "pipeline", "security", "optimization"]


class ORMModel(BaseModel):
    model_config = {"from_attributes": True}


class FileOut(ORMModel):
    name: str
    content: str


class ProjectSummary(ORMModel):
    id: int
    name: str
    language: str
    created_at: datetime
    updated_at: datetime
    file_count: int = 0


class ProjectOut(ProjectSummary):
    files: list[FileOut]
