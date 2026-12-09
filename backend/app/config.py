from pydantic import BaseModel


class Settings(BaseModel):
    # Example settings – extend as needed
    api_key: str | None = None
    debug: bool = False
    # Add more configuration fields here

    class Config:
        env_prefix = "ROGERS_"  # Environment variables start with ROGERS_


# Create a singleton settings instance that can be imported throughout the app
settings = Settings()
