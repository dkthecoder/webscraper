from dataclasses import dataclass, field
from typing import List, Optional, Dict, Any
from datetime import datetime
import uuid

@dataclass
class BusinessContact:
    """
    Data model for storing small-medium business contact information
    """
    business_name: str
    website: Optional[str] = None
    phone: Optional[str] = None
    email: Optional[str] = None
    address: Optional[str] = None
    city: Optional[str] = None
    state: Optional[str] = None
    zip_code: Optional[str] = None
    country: Optional[str] = None
    industry: Optional[str] = None
    subcategory: Optional[str] = None

    # Social media profiles
    social_media: Dict[str, str] = field(default_factory=dict)  # {"facebook": "url", "instagram": "url"}

    # Source and metadata
    source: Optional[str] = None  # "google_maps", "yelp", "website_crawl"
    confidence_score: float = 0.0  # 0-1 scale for data quality
    last_updated: datetime = field(default_factory=datetime.now)

    # Business details
    business_hours: Optional[str] = None
    employee_count_estimate: Optional[str] = None  # "1-5", "6-15", etc.
    year_established: Optional[int] = None
    google_rating: Optional[float] = None
    review_count: Optional[int] = None

    # Email discovery metadata
    email_confidence_score: float = 0.0  # Specific confidence for email
    email_source: Optional[str] = None  # How the email was found
    emails_found: List[Dict[str, Any]] = field(default_factory=list)  # All emails found with metadata

    # Search context
    keywords_matched: List[str] = field(default_factory=list)  # Which keywords matched this business
    search_session_id: Optional[str] = None

    # Unique identifier
    id: str = field(default_factory=lambda: str(uuid.uuid4()))

    def __post_init__(self):
        """Post-initialization processing"""
        if isinstance(self.last_updated, str):
            # Handle string datetime conversion if needed
            self.last_updated = datetime.fromisoformat(self.last_updated)

    def get_full_address(self) -> str:
        """Get formatted full address string"""
        parts = []
        if self.address:
            parts.append(self.address)
        if self.city:
            parts.append(self.city)
        if self.state:
            parts.append(self.state)
        if self.zip_code:
            parts.append(self.zip_code)
        if self.country:
            parts.append(self.country)

        return ", ".join(parts)

    def get_best_email(self) -> Optional[str]:
        """Get the email with highest confidence score"""
        if self.email:
            return self.email

        if self.emails_found:
            # Sort by confidence score and return the best one
            best_email = max(self.emails_found, key=lambda x: x.get('confidence', 0.0))
            return best_email.get('email')

        return None

    def add_email_found(self, email: str, source: str, confidence: float, **metadata):
        """Add a discovered email with metadata"""
        email_data = {
            'email': email,
            'source': source,
            'confidence': confidence,
            'discovered_at': datetime.now(),
            **metadata
        }

        # Avoid duplicates
        existing_emails = [e['email'] for e in self.emails_found]
        if email not in existing_emails:
            self.emails_found.append(email_data)

            # Update primary email if this one has higher confidence
            if confidence > self.email_confidence_score:
                self.email = email
                self.email_source = source
                self.email_confidence_score = confidence

    def add_social_media(self, platform: str, url: str):
        """Add social media profile URL"""
        self.social_media[platform] = url

    def calculate_overall_confidence(self) -> float:
        """Calculate overall data quality confidence score"""
        scores = []

        # Email confidence (weight: 0.3)
        if self.email:
            scores.append(self.email_confidence_score * 0.3)

        # Required fields (weight: 0.4)
        required_score = 0.0
        if self.business_name:
            required_score += 0.25
        if self.phone:
            required_score += 0.25
        if self.address or self.city:
            required_score += 0.25
        if self.website:
            required_score += 0.25

        scores.append(required_score * 0.4)

        # Source reliability (weight: 0.2)
        source_scores = {
            'google_maps': 0.9,
            'yelp': 0.8,
            'website_crawl': 0.7,
            'social_media': 0.6,
            'directory': 0.5
        }
        source_score = source_scores.get(self.source, 0.5)
        scores.append(source_score * 0.2)

        # Metadata completeness (weight: 0.1)
        metadata_score = 0.0
        if self.google_rating:
            metadata_score += 0.2
        if self.business_hours:
            metadata_score += 0.2
        if self.social_media:
            metadata_score += 0.2
        if self.industry:
            metadata_score += 0.2
        if self.year_established:
            metadata_score += 0.2

        scores.append(metadata_score * 0.1)

        self.confidence_score = sum(scores)
        return self.confidence_score

    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary for JSON serialization"""
        data = {
            'id': self.id,
            'business_name': self.business_name,
            'website': self.website,
            'phone': self.phone,
            'email': self.email,
            'address': self.address,
            'city': self.city,
            'state': self.state,
            'zip_code': self.zip_code,
            'country': self.country,
            'industry': self.industry,
            'subcategory': self.subcategory,
            'social_media': self.social_media,
            'source': self.source,
            'confidence_score': self.confidence_score,
            'last_updated': self.last_updated.isoformat(),
            'business_hours': self.business_hours,
            'employee_count_estimate': self.employee_count_estimate,
            'year_established': self.year_established,
            'google_rating': self.google_rating,
            'review_count': self.review_count,
            'email_confidence_score': self.email_confidence_score,
            'email_source': self.email_source,
            'emails_found': self.emails_found,
            'keywords_matched': self.keywords_matched,
            'search_session_id': self.search_session_id
        }

        return data

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> 'BusinessContact':
        """Create BusinessContact from dictionary"""
        # Handle datetime conversion
        if 'last_updated' in data and isinstance(data['last_updated'], str):
            data['last_updated'] = datetime.fromisoformat(data['last_updated'])

        # Handle missing fields with defaults
        defaults = {
            'social_media': {},
            'emails_found': [],
            'keywords_matched': [],
            'confidence_score': 0.0,
            'email_confidence_score': 0.0
        }

        for key, default_value in defaults.items():
            if key not in data:
                data[key] = default_value

        return cls(**data)

@dataclass
class SearchSession:
    """
    Model for tracking search sessions and progress
    """
    session_id: str = field(default_factory=lambda: str(uuid.uuid4()))
    search_name: str = ""
    search_config: Dict[str, Any] = field(default_factory=dict)
    started_at: datetime = field(default_factory=datetime.now)
    completed_at: Optional[datetime] = None
    status: str = "running"  # "running", "completed", "failed", "paused"

    # Progress tracking
    businesses_found: int = 0
    emails_found: int = 0
    errors_encountered: int = 0

    # Results
    results: List[BusinessContact] = field(default_factory=list)
    export_files: List[str] = field(default_factory=list)

    def add_business(self, business: BusinessContact):
        """Add a business to the session results"""
        business.search_session_id = self.session_id
        self.results.append(business)
        self.businesses_found += 1

        if business.email:
            self.emails_found += 1

    def mark_completed(self):
        """Mark session as completed"""
        self.status = "completed"
        self.completed_at = datetime.now()

    def mark_failed(self, error_msg: str = ""):
        """Mark session as failed"""
        self.status = "failed"
        self.completed_at = datetime.now()

    def get_email_success_rate(self) -> float:
        """Calculate email discovery success rate"""
        if self.businesses_found == 0:
            return 0.0
        return self.emails_found / self.businesses_found

    def get_duration(self) -> Optional[float]:
        """Get session duration in seconds"""
        if self.completed_at:
            return (self.completed_at - self.started_at).total_seconds()
        return None

    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary for JSON serialization"""
        return {
            'session_id': self.session_id,
            'search_name': self.search_name,
            'search_config': self.search_config,
            'started_at': self.started_at.isoformat(),
            'completed_at': self.completed_at.isoformat() if self.completed_at else None,
            'status': self.status,
            'businesses_found': self.businesses_found,
            'emails_found': self.emails_found,
            'errors_encountered': self.errors_encountered,
            'results': [business.to_dict() for business in self.results],
            'export_files': self.export_files
        }