from sqlalchemy.orm import relationship, Mapped, mapped_column
from sqlalchemy import String, Integer, Float, Text, DateTime, ForeignKey, Boolean, Enum, UniqueConstraint, Index
from sqlalchemy.sql import func
from .base import Base
import enum
class SourceType(str, enum.Enum):
    WEBSITE="website"; PDF="pdf"; SITEMAP="sitemap"; OTHER="other"
class CostType(str, enum.Enum):
    INGREDIENT="ingredient"; LABOR="labor"; PACKAGING="packaging"; OVERHEAD="overhead"
class Source(Base):
    __tablename__="sources"
    id: Mapped[int]=mapped_column(primary_key=True)
    name: Mapped[str]=mapped_column(String(200), unique=True, nullable=False)
    type: Mapped[SourceType]=mapped_column(Enum(SourceType), default=SourceType.WEBSITE, nullable=False)
    base_url: Mapped[str|None]=mapped_column(String(500))
    is_enabled: Mapped[bool]=mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[DateTime]=mapped_column(DateTime(timezone=True), server_default=func.now())
    documents=relationship("SourceDocument", back_populates="source", cascade="all, delete-orphan")
class SourceDocument(Base):
    __tablename__="source_documents"
    id: Mapped[int]=mapped_column(primary_key=True)
    source_id: Mapped[int]=mapped_column(ForeignKey("sources.id", ondelete="CASCADE"), nullable=False)
    url: Mapped[str]=mapped_column(String(1000), nullable=False)
    content_type: Mapped[str|None]=mapped_column(String(100))
    status_code: Mapped[int|None]=mapped_column(Integer)
    checksum: Mapped[str|None]=mapped_column(String(64))
    external_id: Mapped[str|None]=mapped_column(String(200))
    raw_path: Mapped[str|None]=mapped_column(String(500))
    fetched_at: Mapped[DateTime|None]=mapped_column(DateTime(timezone=True))
    created_at: Mapped[DateTime]=mapped_column(DateTime(timezone=True), server_default=func.now())
    source=relationship("Source", back_populates="documents")
    recipes=relationship("Recipe", back_populates="source_document")
    images=relationship("Image", back_populates="source_document")
    __table_args__=(UniqueConstraint("url", name="uq_source_documents_url"), Index("ix_source_documents_url","url"))
class Chef(Base):
    __tablename__="chefs"
    id: Mapped[int]=mapped_column(primary_key=True)
    name: Mapped[str]=mapped_column(String(200), nullable=False, unique=True)
    affiliation: Mapped[str|None]=mapped_column(String(200))
    bio: Mapped[str|None]=mapped_column(Text)
    created_at: Mapped[DateTime]=mapped_column(DateTime(timezone=True), server_default=func.now())
    recipes=relationship("Recipe", back_populates="chef")
class Technique(Base):
    __tablename__="techniques"
    id: Mapped[int]=mapped_column(primary_key=True)
    name: Mapped[str]=mapped_column(String(200), nullable=False, unique=True)
    category: Mapped[str|None]=mapped_column(String(100))
    description: Mapped[str|None]=mapped_column(Text)
class Ingredient(Base):
    __tablename__="ingredients"
    id: Mapped[int]=mapped_column(primary_key=True)
    name: Mapped[str]=mapped_column(String(200), nullable=False, unique=True)
    category: Mapped[str|None]=mapped_column(String(100))
    notes: Mapped[str|None]=mapped_column(Text)
class DietaryTag(Base):
    __tablename__="dietary_tags"
    id: Mapped[int]=mapped_column(primary_key=True)
    name: Mapped[str]=mapped_column(String(100), nullable=False, unique=True)
class Recipe(Base):
    __tablename__="recipes"
    id: Mapped[int]=mapped_column(primary_key=True)
    title: Mapped[str]=mapped_column(String(300), nullable=False)
    source_document_id: Mapped[int|None]=mapped_column(ForeignKey("source_documents.id", ondelete="SET NULL"))
    chef_id: Mapped[int|None]=mapped_column(ForeignKey("chefs.id", ondelete="SET NULL"))
    cuisine: Mapped[str|None]=mapped_column(String(100))
    yield_quantity: Mapped[float|None]=mapped_column(Float)
    yield_unit: Mapped[str|None]=mapped_column(String(50))
    prep_time_min: Mapped[int|None]=mapped_column(Integer)
    cook_time_min: Mapped[int|None]=mapped_column(Integer)
    total_time_min: Mapped[int|None]=mapped_column(Integer, index=True)
    difficulty: Mapped[str|None]=mapped_column(String(50))
    cost_per_serving_cents: Mapped[int|None]=mapped_column(Integer, index=True)
    calories: Mapped[int|None]=mapped_column(Integer)
    protein_g: Mapped[float|None]=mapped_column(Float)
    carbs_g: Mapped[float|None]=mapped_column(Float)
    fat_g: Mapped[float|None]=mapped_column(Float)
    instructions_text: Mapped[str|None]=mapped_column(Text)
    notes: Mapped[str|None]=mapped_column(Text)
    image_path: Mapped[str|None]=mapped_column(String(500))
    created_at: Mapped[DateTime]=mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[DateTime]=mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())
    source_document=relationship("SourceDocument", back_populates="recipes")
    chef=relationship("Chef", back_populates="recipes")
    ingredients=relationship("RecipeIngredient", back_populates="recipe", cascade="all, delete-orphan")
    techniques=relationship("RecipeTechnique", back_populates="recipe", cascade="all, delete-orphan")
    dietary_tags=relationship("RecipeDietaryTag", back_populates="recipe", cascade="all, delete-orphan")
    costs=relationship("CostComponent", back_populates="recipe", cascade="all, delete-orphan")
    __table_args__=(Index("ix_recipes_title","title"),)
class RecipeIngredient(Base):
    __tablename__="recipe_ingredients"
    id: Mapped[int]=mapped_column(primary_key=True)
    recipe_id: Mapped[int]=mapped_column(ForeignKey("recipes.id", ondelete="CASCADE"), index=True)
    ingredient_id: Mapped[int]=mapped_column(ForeignKey("ingredients.id", ondelete="RESTRICT"), index=True)
    quantity: Mapped[float|None]=mapped_column(Float)
    unit: Mapped[str|None]=mapped_column(String(50))
    prep_note: Mapped[str|None]=mapped_column(String(200))
    substitution_group: Mapped[str|None]=mapped_column(String(100))
    recipe=relationship("Recipe", back_populates="ingredients")
    ingredient=relationship("Ingredient")
    __table_args__=(UniqueConstraint("recipe_id","ingredient_id","prep_note", name="uq_recipe_ingredient_variation"),)
class RecipeTechnique(Base):
    __tablename__="recipe_techniques"
    id: Mapped[int]=mapped_column(primary_key=True)
    recipe_id: Mapped[int]=mapped_column(ForeignKey("recipes.id", ondelete="CASCADE"), index=True)
    technique_id: Mapped[int]=mapped_column(ForeignKey("techniques.id", ondelete="RESTRICT"), index=True)
    recipe=relationship("Recipe", back_populates="techniques")
    technique=relationship("Technique")
    __table_args__=(UniqueConstraint("recipe_id","technique_id", name="uq_recipe_technique"),)
class RecipeDietaryTag(Base):
    __tablename__="recipe_dietary_tags"
    id: Mapped[int]=mapped_column(primary_key=True)
    recipe_id: Mapped[int]=mapped_column(ForeignKey("recipes.id", ondelete="CASCADE"), index=True)
    dietary_tag_id: Mapped[int]=mapped_column(ForeignKey("dietary_tags.id", ondelete="RESTRICT"), index=True)
    recipe=relationship("Recipe", back_populates="dietary_tags")
    tag=relationship("DietaryTag")
    __table_args__=(UniqueConstraint("recipe_id","dietary_tag_id", name="uq_recipe_dietary_tag"),)
class Menu(Base):
    __tablename__="menus"
    id: Mapped[int]=mapped_column(primary_key=True)
    title: Mapped[str]=mapped_column(String(200), nullable=False)
    source_document_id: Mapped[int|None]=mapped_column(ForeignKey("source_documents.id", ondelete="SET NULL"))
    event_type: Mapped[str|None]=mapped_column(String(100))
    min_guests: Mapped[int|None]=mapped_column(Integer)
    max_guests: Mapped[int|None]=mapped_column(Integer)
    per_person_cost_cents: Mapped[int|None]=mapped_column(Integer)
    notes: Mapped[str|None]=mapped_column(Text)
class MenuItem(Base):
    __tablename__="menu_items"
    id: Mapped[int]=mapped_column(primary_key=True)
    menu_id: Mapped[int]=mapped_column(ForeignKey("menus.id", ondelete="CASCADE"), index=True)
    recipe_id: Mapped[int|None]=mapped_column(ForeignKey("recipes.id", ondelete="SET NULL"), index=True)
    course: Mapped[str|None]=mapped_column(String(100))
    station: Mapped[str|None]=mapped_column(String(100))
    is_passed: Mapped[bool|None]=mapped_column(Boolean)
class Image(Base):
    __tablename__="images"
    id: Mapped[int]=mapped_column(primary_key=True)
    source_document_id: Mapped[int|None]=mapped_column(ForeignKey("source_documents.id", ondelete="SET NULL"))
    recipe_id: Mapped[int|None]=mapped_column(ForeignKey("recipes.id", ondelete="SET NULL"))
    url: Mapped[str|None]=mapped_column(String(1000))
    path: Mapped[str|None]=mapped_column(String(500))
    width: Mapped[int|None]=mapped_column(Integer)
    height: Mapped[int|None]=mapped_column(Integer)
    caption: Mapped[str|None]=mapped_column(String(300))
    source_document=relationship("SourceDocument", back_populates="images")
    recipe=relationship("Recipe")
class CostComponent(Base):
    __tablename__="cost_components"
    id: Mapped[int]=mapped_column(primary_key=True)
    recipe_id: Mapped[int]=mapped_column(ForeignKey("recipes.id", ondelete="CASCADE"), index=True)
    ingredient_id: Mapped[int|None]=mapped_column(ForeignKey("ingredients.id", ondelete="SET NULL"))
    cost_type: Mapped["CostType"]=mapped_column(Enum(CostType), default=CostType.INGREDIENT, nullable=False)
    amount_cents: Mapped[int]=mapped_column(Integer, nullable=False)
    unit: Mapped[str|None]=mapped_column(String(50))
    notes: Mapped[str|None]=mapped_column(String(200))
    recipe=relationship("Recipe", back_populates="costs")
