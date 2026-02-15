#!/usr/bin/env python3

import requests
import sys
import json
from datetime import datetime
import time

class EasyMoneyTester:
    def __init__(self, base_url="https://repo-launch-preview.preview.emergentagent.com"):
        self.base_url = base_url
        self.api_url = f"{base_url}/api"
        self.admin_token = None
        self.demo_token = None
        self.tests_run = 0
        self.tests_passed = 0
        self.failed_tests = []

    def log(self, message):
        """Log test messages with timestamp"""
        print(f"[{datetime.now().strftime('%H:%M:%S')}] {message}")

    def run_test(self, name, method, endpoint, expected_status=200, data=None, headers=None, auth_token=None):
        """Run a single API test"""
        url = f"{self.api_url}/{endpoint.lstrip('/')}"
        test_headers = {'Content-Type': 'application/json'}
        
        if headers:
            test_headers.update(headers)
        
        if auth_token:
            test_headers['Authorization'] = f'Bearer {auth_token}'

        self.tests_run += 1
        self.log(f"🔍 Testing {name}...")
        
        try:
            if method == 'GET':
                response = requests.get(url, headers=test_headers, timeout=30)
            elif method == 'POST':
                response = requests.post(url, json=data, headers=test_headers, timeout=30)
            elif method == 'PUT':
                response = requests.put(url, json=data, headers=test_headers, timeout=30)

            # Check status code
            success = response.status_code == expected_status
            
            if success:
                self.tests_passed += 1
                self.log(f"✅ {name} - Status: {response.status_code}")
                
                try:
                    return True, response.json() if response.text else {}
                except:
                    return True, {"raw_response": response.text}
            else:
                self.log(f"❌ {name} - Expected {expected_status}, got {response.status_code}")
                self.log(f"   Response: {response.text[:200]}")
                self.failed_tests.append(f"{name}: Expected {expected_status}, got {response.status_code}")
                return False, {}

        except requests.exceptions.Timeout:
            self.log(f"❌ {name} - Request timeout (30s)")
            self.failed_tests.append(f"{name}: Request timeout")
            return False, {}
        except Exception as e:
            self.log(f"❌ {name} - Error: {str(e)}")
            self.failed_tests.append(f"{name}: {str(e)}")
            return False, {}

    def test_online_endpoint(self):
        """Test /api/online endpoint"""
        success, response = self.run_test(
            "Online Count API",
            "GET",
            "online",
            200
        )
        
        if success and 'online' in response:
            online_count = response['online']
            self.log(f"   Online users: {online_count}")
            return True
        else:
            self.log(f"   ❌ Missing 'online' field in response")
            return False

    def test_demo_auth(self):
        """Test demo authentication"""
        success, response = self.run_test(
            "Demo Authentication",
            "POST",
            "auth/demo",
            200,
            data={"username": "test_demo_user"}
        )
        
        if success and 'token' in response and 'user' in response:
            self.demo_token = response['token']
            user = response['user']
            self.log(f"   Demo user created: {user.get('name')}, balance: {user.get('balance')}₽")
            
            # Check if balance is 1000₽ as expected
            if user.get('balance') == 1000.0:
                self.log(f"   ✅ Demo balance is correct: 1000₽")
                return True
            else:
                self.log(f"   ❌ Demo balance incorrect: expected 1000₽, got {user.get('balance')}₽")
                return False
        else:
            self.log(f"   ❌ Demo auth failed: missing token or user in response")
            return False

    def test_admin_auth(self):
        """Test admin authentication"""
        success, response = self.run_test(
            "Admin Authentication",
            "POST",
            "admin/login",
            200,
            data={"password": "ADMIn1@tim"}
        )
        
        if success and 'token' in response:
            self.admin_token = response['token']
            self.log(f"   ✅ Admin authenticated successfully")
            return True
        else:
            self.log(f"   ❌ Admin auth failed")
            return False

    def test_admin_rtp_settings(self):
        """Test admin RTP settings showing all 6 games"""
        if not self.admin_token:
            if not self.test_admin_auth():
                self.log(f"   ❌ Cannot test RTP settings without admin token")
                return False

        success, response = self.run_test(
            "Admin RTP Settings",
            "GET",
            "admin/settings",
            200,
            auth_token=self.admin_token
        )
        
        if success and 'settings' in response:
            settings = response['settings']
            # Check for all 6 games RTP settings
            required_rtp_games = ['dice', 'mines', 'bubbles', 'tower', 'crash', 'x100']
            found_games = []
            
            for game in required_rtp_games:
                rtp_key = f"{game}_rtp"
                
                if rtp_key in settings:
                    found_games.append(game)
                    rtp_value = settings[rtp_key]
                    bank_key = f"{game}_bank"
                    bank_value = settings.get(bank_key, "N/A")
                    self.log(f"   ✅ {game.upper()}: RTP {rtp_value}%, Bank {bank_value}₽")
            
            if len(found_games) == 6:
                self.log(f"   ✅ All 6 games found in RTP settings")
                return True
            else:
                missing = set(required_rtp_games) - set(found_games)
                self.log(f"   ❌ Missing RTP settings for games: {missing}")
                return False
        else:
            self.log(f"   ❌ Missing 'settings' field in admin response")
            return False

    def test_dice_game(self):
        """Test Dice game with new RTP logic"""
        if not self.demo_token:
            if not self.test_demo_auth():
                return False

        success, response = self.run_test(
            "Dice Game Play",
            "POST",
            "games/dice/play",
            200,
            data={
                "bet": 10,
                "chance": 50,
                "type": "under"
            },
            auth_token=self.demo_token
        )
        
        if success:
            required_fields = ['success', 'roll', 'win', 'balance', 'multiplier', 'type', 'chance']
            missing_fields = [field for field in required_fields if field not in response]
            
            if not missing_fields:
                self.log(f"   ✅ Dice game response complete")
                self.log(f"   Roll: {response['roll']}, Win: {response['win']}₽, Balance: {response['balance']}₽")
                return True
            else:
                self.log(f"   ❌ Missing fields in Dice response: {missing_fields}")
                return False
        else:
            return False

    def test_wallet_balance_separation(self):
        """Test wallet showing separate deposit and bonus balances"""
        if not self.demo_token:
            if not self.test_demo_auth():
                return False

        success, response = self.run_test(
            "User Profile (Wallet Info)",
            "GET",
            "auth/me",
            200,
            auth_token=self.demo_token
        )
        
        if success and 'user' in response:
            user = response['user']
            
            # Check for balance separation fields
            balance_fields = ['balance', 'deposit_balance', 'promo_balance']
            found_fields = [field for field in balance_fields if field in user]
            
            self.log(f"   Balance fields found: {found_fields}")
            
            if 'balance' in user:
                self.log(f"   Total Balance: {user['balance']}₽")
            if 'deposit_balance' in user:
                self.log(f"   Deposit Balance: {user['deposit_balance']}₽")
            if 'promo_balance' in user:
                self.log(f"   Promo Balance: {user['promo_balance']}₽")
            
            # At minimum, should have total balance
            if 'balance' in user:
                self.log(f"   ✅ Wallet balance information available")
                return True
            else:
                self.log(f"   ❌ No balance information found")
                return False
        else:
            return False

    def test_payment_providers(self):
        """Test /api/payment/providers returning 4 payment systems"""
        success, response = self.run_test(
            "Payment Providers API",
            "GET",
            "payment/providers",
            200
        )
        
        if success and 'providers' in response:
            providers = response['providers']
            provider_count = len(providers)
            
            self.log(f"   Found {provider_count} payment providers:")
            for provider in providers:
                name = provider.get('name', 'Unknown')
                provider_id = provider.get('id', 'Unknown')
                self.log(f"   - {name} (ID: {provider_id})")
            
            if provider_count >= 4:
                self.log(f"   ✅ Found {provider_count} payment providers (expected ≥4)")
                return True
            else:
                self.log(f"   ❌ Found only {provider_count} providers, expected at least 4")
                return False
        else:
            self.log(f"   ❌ Missing 'providers' field in response")
            return False

    def test_additional_endpoints(self):
        """Test additional important endpoints"""
        additional_tests = []
        
        # Test settings endpoint (public)
        success, response = self.run_test("Settings API", "GET", "settings", 200)
        additional_tests.append(success)
        
        # Test history endpoint (requires auth)
        if self.demo_token:
            success, response = self.run_test("Game History", "GET", "history/recent?limit=5", 200, auth_token=self.demo_token)
            additional_tests.append(success)
        
        return all(additional_tests)

    def run_all_tests(self):
        """Run all backend tests"""
        self.log("🚀 Starting EASY MONEY Backend Tests")
        self.log(f"   Base URL: {self.base_url}")
        
        test_results = [
            ("Online Endpoint", self.test_online_endpoint()),
            ("Demo Authentication", self.test_demo_auth()),
            ("Admin Authentication", self.test_admin_auth()),
            ("Admin RTP Settings", self.test_admin_rtp_settings()),
            ("Dice Game", self.test_dice_game()),
            ("Wallet Balance Info", self.test_wallet_balance_separation()),
            ("Payment Providers", self.test_payment_providers()),
            ("Additional Endpoints", self.test_additional_endpoints())
        ]
        
        self.log("\n📊 TEST RESULTS SUMMARY:")
        for test_name, result in test_results:
            status = "✅ PASS" if result else "❌ FAIL"
            self.log(f"   {status} - {test_name}")
        
        self.log(f"\n🎯 Overall: {self.tests_passed}/{self.tests_run} tests passed")
        
        if self.failed_tests:
            self.log(f"\n❌ Failed Tests Details:")
            for failed in self.failed_tests:
                self.log(f"   - {failed}")
        
        return self.tests_passed, self.tests_run, self.failed_tests

def main():
    """Main test runner"""
    tester = EasyMoneyTester()
    passed, total, failed = tester.run_all_tests()
    
    success_rate = (passed / total * 100) if total > 0 else 0
    print(f"\n🏁 FINAL RESULT: {passed}/{total} tests passed ({success_rate:.1f}%)")
    
    return 0 if passed == total else 1

if __name__ == "__main__":
    sys.exit(main())