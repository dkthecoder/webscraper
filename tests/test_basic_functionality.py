#!/usr/bin/env python3
"""
Basic functionality tests for SMB Scraper
Tests core components with unit tests
"""

import unittest
import sys
import tempfile
import shutil
from pathlib import Path

# Add src directory to Python path
sys.path.insert(0, str(Path(__file__).parent.parent / "src"))

from models.business import BusinessContact, SearchSession
from data_processing.csv_exporter import CSVExporter
from data_processing.duplicate_detector import DuplicateDetector
from utils.config_loader import ConfigLoader

class TestBusinessModel(unittest.TestCase):
    """Test BusinessContact model functionality"""

    def test_business_creation(self):
        """Test basic business contact creation"""
        business = BusinessContact(
            business_name="Test Business",
            email="test@business.com",
            phone="(555) 123-4567",
            website="https://testbusiness.com"
        )

        self.assertEqual(business.business_name, "Test Business")
        self.assertEqual(business.email, "test@business.com")
        self.assertIsInstance(business.id, str)
        self.assertGreater(len(business.id), 10)

    def test_email_management(self):
        """Test email adding and retrieval"""
        business = BusinessContact(business_name="Test Business")

        # Add emails
        business.add_email_found("info@test.com", "pattern", 0.8)
        business.add_email_found("contact@test.com", "crawl", 0.9)

        # Test best email selection
        best_email = business.get_best_email()
        self.assertEqual(best_email, "contact@test.com")  # Higher confidence

        # Test email list
        self.assertEqual(len(business.emails_found), 2)

    def test_full_address(self):
        """Test full address generation"""
        business = BusinessContact(
            business_name="Test Business",
            address="123 Main St",
            city="Chicago",
            state="IL",
            zip_code="60601",
            country="USA"
        )

        full_address = business.get_full_address()
        expected = "123 Main St, Chicago, IL, 60601, USA"
        self.assertEqual(full_address, expected)

    def test_confidence_calculation(self):
        """Test overall confidence score calculation"""
        business = BusinessContact(
            business_name="Complete Business",
            email="info@complete.com",
            phone="(555) 123-4567",
            website="https://complete.com",
            address="123 Main St",
            source="google_maps"
        )

        business.email_confidence_score = 0.8
        confidence = business.calculate_overall_confidence()

        self.assertGreater(confidence, 0.0)
        self.assertLessEqual(confidence, 1.0)

class TestConfigLoader(unittest.TestCase):
    """Test configuration loading functionality"""

    def setUp(self):
        """Set up test configuration directory"""
        self.temp_dir = tempfile.mkdtemp()
        self.config_dir = Path(self.temp_dir)

        # Create test config files
        search_config = {
            'search_targets': [
                {
                    'name': 'test_search',
                    'activate': True,
                    'country': 'USA',
                    'city': 'Chicago',
                    'keywords': ['restaurant'],
                    'category': 'food_service'
                }
            ],
            'global_settings': {
                'max_results_per_search': 100,
                'duplicate_detection': {'enabled': True}
            },
            'csv_output': {
                'default_format': 'custom',
                'auto_export': True
            }
        }

        email_config = {
            'contact_pages': {'common_urls': ['/contact']},
            'email_patterns': {'high_confidence': ['info@{domain}']},
            'validation': {'check_mx_record': False}
        }

        # Write config files
        import yaml
        with open(self.config_dir / 'search_criteria.yaml', 'w') as f:
            yaml.dump(search_config, f)
        with open(self.config_dir / 'email_patterns.yaml', 'w') as f:
            yaml.dump(email_config, f)

    def tearDown(self):
        """Clean up test files"""
        shutil.rmtree(self.temp_dir)

    def test_config_loading(self):
        """Test configuration file loading"""
        loader = ConfigLoader(str(self.config_dir))
        config = loader.load_all_configs()

        self.assertIn('search_targets', config)
        self.assertIn('global_settings', config)
        self.assertIn('email_patterns', config)

    def test_active_searches(self):
        """Test active search detection"""
        loader = ConfigLoader(str(self.config_dir))
        config = loader.load_all_configs()
        active_searches = loader.get_active_searches(config)

        self.assertEqual(len(active_searches), 1)
        self.assertEqual(active_searches[0]['name'], 'test_search')

class TestCSVExporter(unittest.TestCase):
    """Test CSV export functionality"""

    def setUp(self):
        """Set up test environment"""
        self.temp_dir = tempfile.mkdtemp()
        self.output_dir = Path(self.temp_dir)

        # Create test configuration
        self.config = {
            'csv_output': {
                'output_directory': str(self.output_dir),
                'instantly_format': {
                    'filename_pattern': 'test_{date}_instantly.csv',
                    'columns': [
                        {'field': 'first_name', 'source': 'extracted_from_business_name', 'default': 'Owner'},
                        {'field': 'email', 'source': 'email', 'required': True},
                        {'field': 'company', 'source': 'business_name'}
                    ]
                }
            }
        }

        # Create test businesses
        self.businesses = [
            BusinessContact(
                business_name="Test Restaurant",
                email="info@testrestaurant.com",
                phone="(555) 123-4567"
            ),
            BusinessContact(
                business_name="Another Business",
                email="contact@another.com",
                website="https://another.com"
            )
        ]

    def tearDown(self):
        """Clean up test files"""
        shutil.rmtree(self.temp_dir)

    def test_csv_export(self):
        """Test basic CSV export"""
        exporter = CSVExporter(self.config)
        files = exporter.export_businesses(self.businesses, 'test_search')

        self.assertEqual(len(files), 1)
        self.assertTrue(Path(files[0]).exists())

        # Check file contents
        with open(files[0], 'r') as f:
            content = f.read()
            self.assertIn('first_name,email,company', content)
            self.assertIn('info@testrestaurant.com', content)
            self.assertIn('Test Restaurant', content)

    def test_empty_business_list(self):
        """Test export with empty business list"""
        exporter = CSVExporter(self.config)
        files = exporter.export_businesses([], 'empty_test')

        self.assertEqual(len(files), 0)

class TestDuplicateDetector(unittest.TestCase):
    """Test duplicate detection functionality"""

    def setUp(self):
        """Set up test environment"""
        self.temp_dir = tempfile.mkdtemp()

        self.config = {
            'global_settings': {
                'duplicate_detection': {
                    'enabled': True,
                    'similarity_threshold': 0.8,
                    'match_fields': ['business_name', 'phone', 'website']
                }
            }
        }

        # Create test businesses with duplicates
        self.businesses = [
            BusinessContact(
                business_name="Joe's Restaurant",
                phone="(555) 123-4567",
                email="info@joes.com"
            ),
            BusinessContact(
                business_name="Maria's Shop",
                website="https://marias.com",
                email="contact@marias.com"
            ),
            BusinessContact(
                business_name="Joe's Restaurant",  # Exact name match
                phone="(555) 123-4567",           # Same phone
                email="different@email.com"
            ),
            BusinessContact(
                business_name="Joes Restaurant",   # Similar name
                phone="(555) 999-8888",
                email="joe@restaurant.com"
            )
        ]

    def tearDown(self):
        """Clean up test files"""
        shutil.rmtree(self.temp_dir)

    def test_duplicate_removal(self):
        """Test basic duplicate detection"""
        detector = DuplicateDetector(self.config)
        unique_businesses = detector.remove_duplicates(self.businesses)

        # Should remove at least one duplicate
        self.assertLess(len(unique_businesses), len(self.businesses))

    def test_phone_matching(self):
        """Test phone number exact matching"""
        # Create businesses with same phone
        phone_duplicates = [
            BusinessContact(business_name="Business A", phone="(555) 123-4567"),
            BusinessContact(business_name="Business B", phone="(555) 123-4567")
        ]

        detector = DuplicateDetector(self.config)
        unique_businesses = detector.remove_duplicates(phone_duplicates)

        # Should detect duplicate and keep only one
        self.assertLessEqual(len(unique_businesses), 1)

    def test_website_matching(self):
        """Test website URL exact matching"""
        # Create businesses with same website
        website_duplicates = [
            BusinessContact(business_name="Business A", website="https://example.com"),
            BusinessContact(business_name="Business B", website="https://example.com")
        ]

        detector = DuplicateDetector(self.config)
        unique_businesses = detector.remove_duplicates(website_duplicates)

        self.assertEqual(len(unique_businesses), 1)

class TestSearchSession(unittest.TestCase):
    """Test SearchSession functionality"""

    def test_session_creation(self):
        """Test basic session creation"""
        session = SearchSession(search_name="test_search")

        self.assertEqual(session.search_name, "test_search")
        self.assertEqual(session.status, "running")
        self.assertEqual(session.businesses_found, 0)

    def test_business_addition(self):
        """Test adding businesses to session"""
        session = SearchSession(search_name="test_search")
        business = BusinessContact(
            business_name="Test Business",
            email="test@business.com"
        )

        session.add_business(business)

        self.assertEqual(session.businesses_found, 1)
        self.assertEqual(session.emails_found, 1)
        self.assertEqual(len(session.results), 1)

    def test_email_success_rate(self):
        """Test email success rate calculation"""
        session = SearchSession(search_name="test_search")

        # Add business with email
        business_with_email = BusinessContact(
            business_name="Business 1",
            email="test1@business.com"
        )
        session.add_business(business_with_email)

        # Add business without email
        business_without_email = BusinessContact(business_name="Business 2")
        session.add_business(business_without_email)

        rate = session.get_email_success_rate()
        self.assertEqual(rate, 0.5)  # 1 out of 2 businesses have emails

if __name__ == '__main__':
    # Set up test runner
    unittest.main(verbosity=2)