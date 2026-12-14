"""
Backend API for Amazon Scraper
Converts the Streamlit app to a REST API using Flask
Also serves the frontend (index.html) at root path
"""

from flask import Flask, request, jsonify, send_file, make_response
from flask_cors import CORS
import pandas as pd
import re
import json
import os
import time
import random
import threading
import uuid
from urllib.parse import unquote
from playwright.sync_api import sync_playwright
import io

# ✅ GOOGLE SHEETS IMPORTS
import gspread
from gspread.exceptions import WorksheetNotFound
from oauth2client.service_account import ServiceAccountCredentials

app = Flask(__name__)
CORS(app)

# In-memory storage for job status and results
jobs = {}

# ==========================
# FRONTEND HTML (embedded)
# ==========================
FRONTEND_HTML = """<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Amazon Scraper - Dynamic Frontend</title>
    <script src="https://cdn.tailwindcss.com"></script>
    <link href="https://fonts.googleapis.com/css2?family=Inter:wght@300;400;500;600;700&display=swap" rel="stylesheet">
    <script>
        // Auto-detect API base - works for both local and deployed
        window.API_BASE = window.location.origin + '/api';
        
        tailwind.config = {
            theme: {
                extend: {
                    fontFamily: {
                        sans: ['Inter', 'system-ui', 'sans-serif'],
                    },
                    colors: {
                        primary: {
                            50: '#fff7ed',
                            100: '#ffedd5',
                            200: '#fed7aa',
                            300: '#fdba74',
                            400: '#fb923c',
                            500: '#f97316',
                            600: '#ea580c',
                            700: '#c2410c',
                            800: '#9a3412',
                            900: '#7c2d12',
                        }
                    }
                }
            }
        }
    </script>
    <style>
        * { font-family: 'Inter', system-ui, sans-serif; }
        .animate-fade-in { animation: fadeIn 0.3s ease-out; }
        .animate-slide-up { animation: slideUp 0.4s ease-out; }
        .animate-pulse-slow { animation: pulse 3s cubic-bezier(0.4, 0, 0.6, 1) infinite; }
        @keyframes fadeIn { from { opacity: 0; } to { opacity: 1; } }
        @keyframes slideUp { from { opacity: 0; transform: translateY(10px); } to { opacity: 1; transform: translateY(0); } }
        .scrollbar-thin::-webkit-scrollbar { width: 6px; height: 6px; }
        .scrollbar-thin::-webkit-scrollbar-track { background: #f1f5f9; border-radius: 3px; }
        .scrollbar-thin::-webkit-scrollbar-thumb { background: #cbd5e1; border-radius: 3px; }
        .scrollbar-thin::-webkit-scrollbar-thumb:hover { background: #94a3b8; }
        .table-container::-webkit-scrollbar { height: 8px; }
        .table-container::-webkit-scrollbar-track { background: #f1f5f9; border-radius: 4px; }
        .table-container::-webkit-scrollbar-thumb { background: #cbd5e1; border-radius: 4px; }
        .table-container::-webkit-scrollbar-thumb:hover { background: #94a3b8; }
        .toast { animation: slideInRight 0.3s ease-out; }
        @keyframes slideInRight { from { opacity: 0; transform: translateX(100%); } to { opacity: 1; transform: translateX(0); } }
        .toast.removing { animation: slideOutRight 0.3s ease-in forwards; }
        @keyframes slideOutRight { from { opacity: 1; transform: translateX(0); } to { opacity: 0; transform: translateX(100%); } }
        .progress-ring { transform: rotate(-90deg); }
        .progress-ring-circle { transition: stroke-dashoffset 0.3s ease; }
    </style>
</head>
<body class="bg-gray-50 min-h-screen">
    <!-- Navigation -->
    <nav class="bg-white border-b border-gray-200 sticky top-0 z-50 shadow-sm">
        <div class="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8">
            <div class="flex items-center justify-between h-16">
                <div class="flex items-center gap-3">
                    <div class="w-10 h-10 bg-primary-500 rounded-lg flex items-center justify-center">
                        <svg class="w-6 h-6 text-white" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                            <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M13 2L3 14h9l-1 8 10-12h-9l1-8z"/>
                        </svg>
                    </div>
                    <span class="text-xl font-bold text-gray-900">Amazon Scraper</span>
                </div>
                <div class="flex items-center gap-4">
                    <span class="text-sm text-gray-500 hidden sm:block" id="connectionStatus">
                        <span class="w-2 h-2 bg-green-500 rounded-full mr-1.5 animate-pulse"></span>
                        Connected
                    </span>
                    <button onclick="toggleTheme()" class="p-2 rounded-lg hover:bg-gray-100 transition-colors" aria-label="Toggle theme">
                        <svg id="themeIcon" class="w-5 h-5 text-gray-600" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                            <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M20.354 15.354A9 9 0 018.646 3.646 9.003 9.003 0 0012 21a9.003 9.003 0 008.354-5.646z"/>
                        </svg>
                    </button>
                </div>
            </div>
        </div>
    </nav>

    <!-- Main Content -->
    <main class="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-8">
        <!-- Header Section -->
        <div class="mb-8 animate-fade-in">
            <h1 class="text-3xl sm:text-4xl font-bold text-gray-900 mb-2">Dynamic Amazon Product Scraper</h1>
            <p class="text-gray-600">Extract product data from Amazon URLs, ASINs, or mixed text with real-time progress tracking</p>
        </div>

        <!-- Input Section -->
        <div class="grid grid-cols-1 lg:grid-cols-3 gap-6 mb-8">
            <!-- Input Card -->
            <div class="lg:col-span-2 bg-white rounded-xl border border-gray-200 shadow-sm p-6 animate-slide-up">
                <div class="flex items-center justify-between mb-4">
                    <h2 class="text-lg font-semibold text-gray-900">Input URLs / ASINs</h2>
                    <span class="text-sm text-gray-500" id="urlCount">0 URLs detected</span>
                </div>
                
                <div class="relative">
                    <textarea 
                        id="urlInput" 
                        class="w-full h-48 p-4 border border-gray-300 rounded-lg focus:ring-2 focus:ring-primary-500 focus:border-transparent resize-none text-sm font-mono placeholder-gray-400"
                        placeholder="Paste Amazon URLs, ASINs, or mixed text (any format)

Examples:
https://www.amazon.in/dp/B0F26D2NTW
B08SJ3H6D2, B08232G8ZX
Check out B0BT16QSYW and https://www.amazon.in/dp/B0BT1WFYL1?ref=test
[Product Name](https://www.amazon.in/dp/B08SJ3H6D2)"></textarea>
                    <div class="absolute bottom-2 right-2 text-xs text-gray-400 pointer-events-none">
                        <span id="charCount">0</span> characters
                    </div>
                </div>

                <div class="mt-4 flex flex-wrap gap-3">
                    <input 
                        type="text" 
                        id="sheetNameInput" 
                        class="flex-1 min-w-[200px] px-4 py-2.5 border border-gray-300 rounded-lg focus:ring-2 focus:ring-primary-500 focus:border-transparent text-sm"
                        placeholder="Google Sheet Tab Name (optional)"
                    >
                    <button 
                        onclick="startScraping()" 
                        id="startBtn"
                        class="px-6 py-2.5 bg-primary-600 text-white font-medium rounded-lg hover:bg-primary-700 focus:ring-2 focus:ring-primary-500 focus:ring-offset-2 transition-colors disabled:opacity-50 disabled:cursor-not-allowed flex items-center gap-2"
                    >
                        <svg class="w-5 h-5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                            <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M13 2L3 14h9l-1 8 10-12h-9l1-8z"/>
                        </svg>
                        Start Scraping
                    </button>
                </div>

                <div class="mt-4 p-3 bg-gray-50 rounded-lg border border-gray-200">
                    <p class="text-sm text-gray-600 mb-2 font-medium">Supported formats:</p>
                    <div class="grid grid-cols-2 sm:grid-cols-4 gap-2 text-xs text-gray-500">
                        <span class="flex items-center gap-1"><code class="bg-gray-200 px-1.5 py-0.5 rounded">https://amazon.in/dp/B08SJ3H6D2</code></span>
                        <span class="flex items-center gap-1"><code class="bg-gray-200 px-1.5 py-0.5 rounded">B08SJ3H6D2</code></span>
                        <span class="flex items-center gap-1"><code class="bg-gray-200 px-1.5 py-0.5 rounded">B08SJ3H6D2, B08232G8ZX</code></span>
                        <span class="flex items-center gap-1"><code class="bg-gray-200 px-1.5 py-0.5 rounded">Markdown links [text](url)</code></span>
                    </div>
                </div>
            </div>

            <!-- Quick Actions Card -->
            <div class="bg-white rounded-xl border border-gray-200 shadow-sm p-6 animate-slide-up" style="animation-delay: 0.1s;">
                <h2 class="text-lg font-semibold text-gray-900 mb-4">Quick Actions</h2>
                <div class="space-y-3">
                    <button onclick="loadSampleData()" class="w-full px-4 py-3 border border-gray-200 rounded-lg hover:bg-gray-50 hover:border-gray-300 transition-colors text-left flex items-center gap-3">
                        <div class="w-10 h-10 bg-primary-100 rounded-lg flex items-center justify-center">
                            <svg class="w-5 h-5 text-primary-600" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                                <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M4 16l4.586-4.586a2 2 0 012.828 0L16 16m-2-2l1.586-1.586a2 2 0 012.828 0L20 14m-6-6h.01M6 20h12a2 2 0 002-2V6a2 2 0 00-2-2H6a2 2 0 00-2 2v12a2 2 0 002 2z"/>
                            </svg>
                        </div>
                        <div>
                            <p class="font-medium text-gray-900">Load Sample Data</p>
                            <p class="text-xs text-gray-500">Test with example URLs</p>
                        </div>
                    </button>
                    
                    <button onclick="clearInput()" class="w-full px-4 py-3 border border-gray-200 rounded-lg hover:bg-gray-50 hover:border-gray-300 transition-colors text-left flex items-center gap-3">
                        <div class="w-10 h-10 bg-red-100 rounded-lg flex items-center justify-center">
                            <svg class="w-5 h-5 text-red-600" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                                <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M6 18L18 6M6 6l12 12"/>
                            </svg>
                        </div>
                        <div>
                            <p class="font-medium text-gray-900">Clear Input</p>
                            <p class="text-xs text-gray-500">Reset the textarea</p>
                        </div>
                    </button>

                    <button onclick="exportAllJobs()" class="w-full px-4 py-3 border border-gray-200 rounded-lg hover:bg-gray-50 hover:border-gray-300 transition-colors text-left flex items-center gap-3">
                        <div class="w-10 h-10 bg-green-100 rounded-lg flex items-center justify-center">
                            <svg class="w-5 h-5 text-green-600" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                                <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M4 16v1a3 3 0 003 3h10a3 3 0 003-3v-1m-4-4l-4 4m0 0l-4-4m4 4V4"/>
                            </svg>
                        </div>
                        <div>
                            <p class="font-medium text-gray-900">Export All Jobs</p>
                            <p class="text-xs text-gray-500">Download all results</p>
                        </div>
                    </button>
                </div>

                <div class="mt-6 pt-6 border-t border-gray-200">
                    <h3 class="font-medium text-gray-900 mb-3">Recent Jobs</h3>
                    <div id="recentJobs" class="space-y-2 max-h-60 overflow-y-auto scrollbar-thin">
                        <p class="text-sm text-gray-500 text-center py-4">No recent jobs</p>
                    </div>
                </div>
            </div>
        </div>

        <!-- Progress Section (Hidden initially) -->
        <div id="progressSection" class="hidden mb-8 animate-slide-up">
            <div class="bg-white rounded-xl border border-gray-200 shadow-sm p-6">
                <div class="flex items-center justify-between mb-4">
                    <h2 class="text-lg font-semibold text-gray-900">Scraping Progress</h2>
                    <button onclick="cancelJob()" id="cancelBtn" class="px-4 py-2 text-red-600 hover:bg-red-50 rounded-lg font-medium transition-colors hidden">
                        Cancel Job
                    </button>
                </div>
                
                <div class="space-y-4">
                    <div>
                        <div class="flex items-center justify-between text-sm mb-2">
                            <span class="text-gray-600" id="progressStatus">Starting...</span>
                            <span class="font-medium text-gray-900" id="progressPercent">0%</span>
                        </div>
                        <div class="h-2 bg-gray-200 rounded-full overflow-hidden">
                            <div id="progressBar" class="h-full bg-primary-600 rounded-full transition-all duration-300" style="width: 0%"></div>
                        </div>
                    </div>

                    <div class="grid grid-cols-1 sm:grid-cols-3 gap-4">
                        <div class="bg-gray-50 rounded-lg p-4 text-center">
                            <p class="text-2xl font-bold text-primary-600" id="completedCount">0</p>
                            <p class="text-xs text-gray-500">Completed</p>
                        </div>
                        <div class="bg-gray-50 rounded-lg p-4 text-center">
                            <p class="text-2xl font-bold text-gray-600" id="totalCount">0</p>
                            <p class="text-xs text-gray-500">Total URLs</p>
                        </div>
                        <div class="bg-gray-50 rounded-lg p-4 text-center">
                            <p class="text-2xl font-bold text-gray-600" id="elapsedTime">0s</p>
                            <p class="text-xs text-gray-500">Elapsed</p>
                        </div>
                    </div>

                    <div class="p-3 bg-gray-50 rounded-lg border border-gray-200">
                        <p class="text-sm text-gray-600" id="sheetsStatus"></p>
                    </div>
                </div>
            </div>
        </div>

        <!-- Results Section -->
        <div id="resultsSection" class="hidden animate-slide-up">
            <div class="bg-white rounded-xl border border-gray-200 shadow-sm overflow-hidden">
                <div class="p-6 border-b border-gray-200 flex flex-wrap items-center justify-between gap-4">
                    <div>
                        <h2 class="text-lg font-semibold text-gray-900" id="resultsTitle">Results</h2>
                        <p class="text-sm text-gray-500" id="resultsSubtitle"></p>
                    </div>
                    <div class="flex items-center gap-3">
                        <select id="pageSize" onchange="renderTable()" class="px-3 py-2 border border-gray-300 rounded-lg text-sm focus:ring-2 focus:ring-primary-500 focus:border-transparent">
                            <option value="10">10 per page</option>
                            <option value="25" selected>25 per page</option>
                            <option value="50">50 per page</option>
                            <option value="100">100 per page</option>
                        </select>
                        <button onclick="downloadCSV()" class="px-4 py-2 bg-primary-600 text-white rounded-lg hover:bg-primary-700 font-medium transition-colors flex items-center gap-2">
                            <svg class="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                                <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M4 16v1a3 3 0 003 3h10a3 3 0 003-3v-1m-4-4l-4 4m0 0l-4-4m4 4V4"/>
                            </svg>
                            Download CSV
                        </button>
                    </div>
                </div>

                <!-- Filters -->
                <div class="p-4 border-b border-gray-200 bg-gray-50">
                    <div class="flex flex-wrap gap-4">
                        <div class="flex-1 min-w-[200px]">
                            <label class="block text-xs font-medium text-gray-500 mb-1">Search</label>
                            <input type="text" id="searchInput" placeholder="Search all columns..." oninput="filterTable()" class="w-full px-3 py-2 border border-gray-300 rounded-lg text-sm focus:ring-2 focus:ring-primary-500 focus:border-transparent">
                        </div>
                        <div class="flex-1 min-w-[150px]">
                            <label class="block text-xs font-medium text-gray-500 mb-1">Stock Status</label>
                            <select id="stockFilter" onchange="filterTable()" class="w-full px-3 py-2 border border-gray-300 rounded-lg text-sm focus:ring-2 focus:ring-primary-500 focus:border-transparent">
                                <option value="">All</option>
                                <option value="In stock">In stock</option>
                                <option value="Currently unavailable">Currently unavailable</option>
                                <option value="Not found">Not found</option>
                            </select>
                        </div>
                        <div class="flex-1 min-w-[150px]">
                            <label class="block text-xs font-medium text-gray-500 mb-1">Variation</label>
                            <select id="variationFilter" onchange="filterTable()" class="w-full px-3 py-2 border border-gray-300 rounded-lg text-sm focus:ring-2 focus:ring-primary-500 focus:border-transparent">
                                <option value="">All</option>
                                <option value="Yes">Yes</option>
                                <option value="No">No</option>
                            </select>
                        </div>
                        <div class="flex items-end">
                            <button onclick="clearFilters()" class="px-4 py-2 text-sm text-gray-600 hover:text-gray-900 font-medium">Clear Filters</button>
                        </div>
                    </div>
                </div>

                <!-- Table -->
                <div class="overflow-x-auto table-container">
                    <table class="w-full" id="resultsTable">
                        <thead class="bg-gray-50 sticky top-0">
                            <tr>
                                <th class="px-4 py-3 text-left text-xs font-semibold text-gray-500 uppercase tracking-wider">ASIN</th>
                                <th class="px-4 py-3 text-left text-xs font-semibold text-gray-500 uppercase tracking-wider">Title</th>
                                <th class="px-4 py-3 text-left text-xs font-semibold text-gray-500 uppercase tracking-wider">Price</th>
                                <th class="px-4 py-3 text-left text-xs font-semibold text-gray-500 uppercase tracking-wider">MRP</th>
                                <th class="px-4 py-3 text-left text-xs font-semibold text-gray-500 uppercase tracking-wider">Rating</th>
                                <th class="px-4 py-3 text-left text-xs font-semibold text-gray-500 uppercase tracking-wider">Reviews</th>
                                <th class="px-4 py-3 text-left text-xs font-semibold text-gray-500 uppercase tracking-wider">BSR</th>
                                <th class="px-4 py-3 text-left text-xs font-semibold text-gray-500 uppercase tracking-wider">Deal</th>
                                <th class="px-4 py-3 text-left text-xs font-semibold text-gray-500 uppercase tracking-wider">Stock</th>
                                <th class="px-4 py-3 text-left text-xs font-semibold text-gray-500 uppercase tracking-wider">Variation</th>
                                <th class="px-4 py-3 text-left text-xs font-semibold text-gray-500 uppercase tracking-wider">Seller</th>
                                <th class="px-4 py-3 text-left text-xs font-semibold text-gray-500 uppercase tracking-wider">Time</th>
                            </tr>
                        </thead>
                        <tbody id="tableBody" class="divide-y divide-gray-200">
                        </tbody>
                    </table>
                </div>

                <!-- Empty State -->
                <div id="emptyState" class="hidden p-12 text-center">
                    <svg class="mx-auto h-12 w-12 text-gray-400" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                        <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M9 12h6m-6 4h6m2 5H7a2 2 0 01-2-2V5a2 2 0 012-2h5.586a1 1 0 01.707.293l5.414 5.414a1 1 0 01.293.707V19a2 2 0 01-2 2z"/>
                    </svg>
                    <h3 class="mt-2 text-sm font-medium text-gray-900">No results</h3>
                    <p class="mt-1 text-sm text-gray-500">Start a scraping job to see results</p>
                </div>

                <!-- Pagination -->
                <div class="p-4 border-t border-gray-200 flex items-center justify-between" id="pagination">
                    <p class="text-sm text-gray-500" id="paginationInfo">Showing 0 of 0 results</p>
                    <div class="flex gap-2" id="paginationControls">
                    </div>
                </div>
            </div>
        </div>

        <!-- Stats Cards (shown after completion) -->
        <div id="statsSection" class="hidden grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4 mb-8 animate-slide-up">
            <div class="bg-white rounded-xl border border-gray-200 shadow-sm p-6">
                <div class="flex items-center gap-4">
                    <div class="w-12 h-12 bg-primary-100 rounded-xl flex items-center justify-center">
                        <svg class="w-6 h-6 text-primary-600" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                            <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M9 12l2 2 4-4m6 2a9 9 0 11-18 0 9 9 0 0118 0z"/>
                        </svg>
                    </div>
                    <div>
                        <p class="text-2xl font-bold text-gray-900" id="statSuccess">0</p>
                        <p class="text-sm text-gray-500">Successful</p>
                    </div>
                </div>
            </div>
            <div class="bg-white rounded-xl border border-gray-200 shadow-sm p-6">
                <div class="flex items-center gap-4">
                    <div class="w-12 h-12 bg-red-100 rounded-xl flex items-center justify-center">
                        <svg class="w-6 h-6 text-red-600" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                            <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M10 14l2-2m0 0l2-2m-2 2l-2-2m2 2l2 2m7-2a9 9 0 11-18 0 9 9 0 0118 0z"/>
                        </svg>
                    </div>
                    <div>
                        <p class="text-2xl font-bold text-gray-900" id="statFailed">0</p>
                        <p class="text-sm text-gray-500">Failed</p>
                    </div>
                </div>
            </div>
            <div class="bg-white rounded-xl border border-gray-200 shadow-sm p-6">
                <div class="flex items-center gap-4">
                    <div class="w-12 h-12 bg-green-100 rounded-xl flex items-center justify-center">
                        <svg class="w-6 h-6 text-green-600" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                            <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M12 8c-1.657 0-3 .895-3 2s1.343 2 3 2 3 .895 3 2-1.343 2-3 2m0-8c1.11 0 2.08.402 2.599 1M12 8V7m0 1v8m0 0v1m0-1c-1.11 0-2.08-.402-2.599-1M21 12a9 9 0 11-18 0 9 9 0 0118 0z"/>
                        </svg>
                    </div>
                    <div>
                        <p class="text-2xl font-bold text-gray-900" id="statInStock">0</p>
                        <p class="text-sm text-gray-500">In Stock</p>
                    </div>
                </div>
            </div>
            <div class="bg-white rounded-xl border border-gray-200 shadow-sm p-6">
                <div class="flex items-center gap-4">
                    <div class="w-12 h-12 bg-purple-100 rounded-xl flex items-center justify-center">
                        <svg class="w-6 h-6 text-purple-600" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                            <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M13 10V3L4 14h7v7l9-11h-7z"/>
                        </svg>
                    </div>
                    <div>
                        <p class="text-2xl font-bold text-gray-900" id="statAvgTime">0s</p>
                        <p class="text-sm text-gray-500">Avg Time</p>
                    </div>
                </div>
            </div>
        </div>
    </main>

    <!-- Toast Container -->
    <div id="toastContainer" class="fixed bottom-6 right-6 z-50 space-y-2"></div>

    <!-- Modal for Job Details -->
    <div id="jobModal" class="fixed inset-0 bg-black bg-opacity-50 hidden items-center justify-center z-50 p-4">
        <div class="bg-white rounded-xl shadow-xl max-w-3xl w-full max-h-[90vh] overflow-hidden">
            <div class="p-6 border-b border-gray-200 flex items-center justify-between">
                <h3 class="text-lg font-semibold text-gray-900">Job Details</h3>
                <button onclick="closeModal()" class="p-2 hover:bg-gray-100 rounded-lg transition-colors">
                    <svg class="w-5 h-5 text-gray-500" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                        <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M6 18L18 6M6 6l12 12"/>
                    </svg>
                </button>
            </div>
            <div class="p-6 overflow-y-auto max-h-[calc(90vh-120px)]" id="modalContent">
            </div>
        </div>
    </div>

    <script>
        // ==========================
        // CONFIGURATION
        // ==========================
        const API_BASE = 'http://localhost:5000/api';
        let currentJobId = null;
        let allResults = [];
        let filteredResults = [];
        let currentPage = 1;
        let pageSize = 25;
        let startTime = null;
        let progressInterval = null;

        // ==========================
        // UTILITY FUNCTIONS
        // ==========================
        function showToast(message, type = 'info', duration = 4000) {
            const container = document.getElementById('toastContainer');
            const toast = document.createElement('div');
            toast.className = `toast flex items-center gap-3 px-4 py-3 rounded-lg shadow-lg min-w-[280px] max-w-md ${
                type === 'success' ? 'bg-green-600 text-white' :
                type === 'error' ? 'bg-red-600 text-white' :
                type === 'warning' ? 'bg-yellow-600 text-white' :
                'bg-blue-600 text-white'
            }`;
            
            const icons = {
                success: '<svg class="w-5 h-5 flex-shrink-0" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M5 13l4 4L19 7"/></svg>',
                error: '<svg class="w-5 h-5 flex-shrink-0" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M6 18L18 6M6 6l12 12"/></svg>',
                warning: '<svg class="w-5 h-5 flex-shrink-0" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M12 9v2m0 4h.01m-6.938 4h13.856c1.54 0 2.502-1.667 1.732-3L13.732 4c-.77-1.333-2.694-1.333-3.464 0L3.34 16c-.77 1.333.192 3 1.732 3z"/></svg>',
                info: '<svg class="w-5 h-5 flex-shrink-0" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M13 16h-1v-4h-1m1-4h.01M21 12a9 9 0 11-18 0 9 9 0 0118 0z"/></svg>'
            };

            toast.innerHTML = `${icons[type]}<span class="flex-1 text-sm">${message}</span><button onclick="this.parentElement.classList.add('removing'); setTimeout(() => this.parentElement.remove(), 300)" class="text-white/70 hover:text-white transition-opacity"><svg class="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M6 18L18 6M6 6l12 12"/></svg></button>`;
            
            container.appendChild(toast);
            
            setTimeout(() => {
                if (toast.parentElement) {
                    toast.classList.add('removing');
                    setTimeout(() => toast.remove(), 300);
                }
            }, duration);
        }

        function formatTime(seconds) {
            if (seconds < 60) return `${seconds.toFixed(1)}s`;
            const mins = Math.floor(seconds / 60);
            const secs = Math.floor(seconds % 60);
            return `${mins}m ${secs}s`;
        }

        function truncateText(text, maxLength = 50) {
            if (!text || text === 'Not found' || text === 'ERROR') return text;
            return text.length > maxLength ? text.substring(0, maxLength) + '...' : text;
        }

        function getStatusBadgeClass(value) {
            if (!value) return 'bg-gray-100 text-gray-600';
            const v = value.toLowerCase();
            if (v.includes('in stock')) return 'bg-green-100 text-green-700';
            if (v.includes('unavailable') || v.includes('out of stock')) return 'bg-red-100 text-red-700';
            if (v === 'yes') return 'bg-blue-100 text-blue-700';
            if (v === 'no') return 'bg-gray-100 text-gray-700';
            if (v.includes('error') || v.includes('captcha') || v.includes('sign-in') || v.includes('not found')) return 'bg-red-100 text-red-700';
            return 'bg-gray-100 text-gray-700';
        }

        // ==========================
        // API FUNCTIONS
        // ==========================
        async function apiRequest(endpoint, options = {}) {
            const API_BASE = window.API_BASE || 'http://localhost:5000/api';
            try {
                const response = await fetch(`${API_BASE}${endpoint}`, {
                    headers: {
                        'Content-Type': 'application/json',
                        ...options.headers
                    },
                    ...options
                });
                
                const data = await response.json();
                
                if (!response.ok) {
                    throw new Error(data.error || `HTTP ${response.status}`);
                }
                
                return data;
            } catch (error) {
                console.error('API Error:', error);
                throw error;
            }
        }

        async function extractAsins(text) {
            return await apiRequest('/extract-asins', {
                method: 'POST',
                body: JSON.stringify({ text })
            });
        }

        async function startScrapeJob(text, sheetName) {
            return await apiRequest('/scrape', {
                method: 'POST',
                body: JSON.stringify({ text, sheet_name: sheetName })
            });
        }

        async function getJobStatus(jobId) {
            return await apiRequest(`/job/${jobId}`);
        }

        async function cancelJobApi(jobId) {
            return await apiRequest(`/job/${jobId}/cancel`, { method: 'POST' });
        }

        async function downloadJobCsv(jobId) {
            const response = await fetch(`${API_BASE}/job/${jobId}/download`);
            if (!response.ok) throw new Error('Download failed');
            
            const blob = await response.blob();
            const url = window.URL.createObjectURL(blob);
            const a = document.createElement('a');
            a.href = url;
            a.download = `amazon_products_${jobId.slice(0, 8)}.csv`;
            document.body.appendChild(a);
            a.click();
            window.URL.revokeObjectURL(url);
            document.body.removeChild(a);
        }

        async function listJobs() {
            return await apiRequest('/jobs');
        }

        // ==========================
        // INPUT HANDLING
        // ==========================
        const urlInput = document.getElementById('urlInput');
        const urlCount = document.getElementById('urlCount');
        const charCount = document.getElementById('charCount');
        const startBtn = document.getElementById('startBtn');

        urlInput.addEventListener('input', debounce(async () => {
            const text = urlInput.value;
            charCount.textContent = text.length;
            
            if (text.trim().length > 10) {
                try {
                    const result = await extractAsins(text);
                    urlCount.textContent = `${result.count} URL${result.count !== 1 ? 's' : ''} detected`;
                    urlCount.className = result.count > 0 ? 'text-sm text-green-600' : 'text-sm text-gray-500';
                } catch (e) {
                    urlCount.textContent = 'Error detecting URLs';
                    urlCount.className = 'text-sm text-red-600';
                }
            } else {
                urlCount.textContent = '0 URLs detected';
                urlCount.className = 'text-sm text-gray-500';
            }
        }, 300));

        function debounce(fn, delay) {
            let timeoutId;
            return (...args) => {
                clearTimeout(timeoutId);
                timeoutId = setTimeout(() => fn(...args), delay);
            };
        }

        function clearInput() {
            urlInput.value = '';
            charCount.textContent = '0';
            urlCount.textContent = '0 URLs detected';
            urlCount.className = 'text-sm text-gray-500';
        }

        function loadSampleData() {
            const sample = `https://www.amazon.in/dp/B0F26D2NTW
B08SJ3H6D2, B08232G8ZX
Check out B0BT16QSYW and https://www.amazon.in/dp/B0BT1WFYL1?ref=test
[Sample Product](https://www.amazon.in/dp/B08SJ3H6D2)`;
            urlInput.value = sample;
            charCount.textContent = sample.length;
            urlInput.dispatchEvent(new Event('input'));
            showToast('Sample data loaded', 'success');
        }

        // ==========================
        // SCRAPING FLOW
        // ==========================
        async function startScraping() {
            const text = urlInput.value.trim();
            const sheetName = document.getElementById('sheetNameInput').value.trim();

            if (!text) {
                showToast('Please enter URLs or ASINs', 'warning');
                return;
            }

            startBtn.disabled = true;
            startBtn.innerHTML = `<svg class="animate-spin -ml-1 mr-2 h-5 w-5 text-white" fill="none" viewBox="0 0 24 24"><circle class="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" stroke-width="4"></circle><path class="opacity-75" fill="currentColor" d="M4 12a8 8 0 018-8V0C5.373 0 0 5.373 0 12h4zm2 5.291A7.962 7.962 0 014 12H0c0 3.042 1.135 5.824 3 7.938l3-2.647z"></path></svg>Starting...`;

            try {
                const result = await startScrapeJob(text, sheetName);
                currentJobId = result.job_id;
                
                showProgressSection(result.total_urls);
                startPolling();
                showToast(`Scraping started for ${result.total_urls} URLs`, 'success');
            } catch (error) {
                showToast(`Failed to start scraping: ${error.message}`, 'error');
                resetStartButton();
            }
        }

        function showProgressSection(totalUrls) {
            document.getElementById('progressSection').classList.remove('hidden');
            document.getElementById('resultsSection').classList.add('hidden');
            document.getElementById('statsSection').classList.add('hidden');
            document.getElementById('cancelBtn').classList.remove('hidden');
            
            document.getElementById('totalCount').textContent = totalUrls;
            document.getElementById('completedCount').textContent = '0';
            document.getElementById('progressPercent').textContent = '0%';
            document.getElementById('progressBar').style.width = '0%';
            document.getElementById('progressStatus').textContent = 'Starting...';
            document.getElementById('elapsedTime').textContent = '0s';
            document.getElementById('sheetsStatus').textContent = '';
            
            startTime = Date.now();
        }

        function resetStartButton() {
            startBtn.disabled = false;
            startBtn.innerHTML = `<svg class="w-5 h-5" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M13 2L3 14h9l-1 8 10-12h-9l1-8z"/></svg>Start Scraping`;
        }

        async function cancelJob() {
            if (!currentJobId) return;
            
            try {
                await cancelJobApi(currentJobId);
                showToast('Job cancelled', 'info');
                resetProgressSection();
            } catch (error) {
                showToast(`Failed to cancel: ${error.message}`, 'error');
            }
        }

        function resetProgressSection() {
            document.getElementById('progressSection').classList.add('hidden');
            document.getElementById('cancelBtn').classList.add('hidden');
            resetStartButton();
            if (progressInterval) clearInterval(progressInterval);
        }

        // ==========================
        // POLLING
        // ==========================
        function startPolling() {
            if (progressInterval) clearInterval(progressInterval);
            
            progressInterval = setInterval(async () => {
                if (!currentJobId) return;
                
                try {
                    const job = await getJobStatus(currentJobId);
                    updateProgressUI(job);
                    
                    if (job.status === 'Completed' || job.status === 'Cancelled' || job.status === 'Error') {
                        clearInterval(progressInterval);
                        handleJobComplete(job);
                    }
                } catch (error) {
                    console.error('Polling error:', error);
                }
            }, 2000);
        }

        function updateProgressUI(job) {
            const progress = job.progress || 0;
            const results = job.results || [];
            
            document.getElementById('progressPercent').textContent = `${progress}%`;
            document.getElementById('progressBar').style.width = `${progress}%`;
            document.getElementById('completedCount').textContent = results.length;
            document.getElementById('progressStatus').textContent = job.status;
            
            if (startTime) {
                const elapsed = (Date.now() - startTime) / 1000;
                document.getElementById('elapsedTime').textContent = formatTime(elapsed);
            }
            
            if (job.sheets_status) {
                document.getElementById('sheetsStatus').textContent = job.sheets_status;
            }
        }

        function handleJobComplete(job) {
            resetProgressSection();
            
            if (job.status === 'Error') {
                showToast(`Job failed: ${job.error || 'Unknown error'}`, 'error');
                return;
            }
            
            if (job.status === 'Cancelled') {
                showToast('Job was cancelled', 'warning');
                return;
            }
            
            allResults = job.results || [];
            filteredResults = [...allResults];
            currentPage = 1;
            
            showResults(job);
            updateStats(job);
            loadRecentJobs();
            showToast(`Scraping completed! ${allResults.length} products scraped`, 'success');
        }

        // ==========================
        // RESULTS DISPLAY
        // ==========================
        function showResults(job) {
            document.getElementById('resultsSection').classList.remove('hidden');
            document.getElementById('statsSection').classList.remove('hidden');
            
            document.getElementById('resultsTitle').textContent = `Results (${job.results?.length || 0} products)`;
            document.getElementById('resultsSubtitle').textContent = `Job ID: ${job.id.slice(0, 8)}... • ${job.sheet_sync_title ? `Synced to ${job.sheet_sync_title}` : 'No Google Sheets sync'}`;
            
            renderTable();
            updatePagination();
        }

        function renderTable() {
            const tbody = document.getElementById('tableBody');
            const emptyState = document.getElementById('emptyState');
            const pageSize = parseInt(document.getElementById('pageSize').value);
            
            const start = (currentPage - 1) * pageSize;
            const end = start + pageSize;
            const pageData = filteredResults.slice(start, end);
            
            if (pageData.length === 0) {
                tbody.innerHTML = '';
                emptyState.classList.remove('hidden');
                return;
            }
            
            emptyState.classList.add('hidden');
            
            tbody.innerHTML = pageData.map((row, index) => `
                <tr class="hover:bg-gray-50 transition-colors" data-index="${start + index}">
                    <td class="px-4 py-3">
                        <a href="${row.URL}" target="_blank" class="font-mono text-sm text-primary-600 hover:underline">${row.ASIN}</a>
                    </td>
                    <td class="px-4 py-3 max-w-xs">
                        <div class="text-sm text-gray-900 truncate" title="${row.Title}">${truncateText(row.Title, 60)}</div>
                    </td>
                    <td class="px-4 py-3">
                        <span class="text-sm font-medium text-gray-900">${row.sales_price || 'Not found'}</span>
                    </td>
                    <td class="px-4 py-3">
                        <span class="text-sm text-gray-500 line-through">${row.MRP || 'Not found'}</span>
                    </td>
                    <td class="px-4 py-3">
                        <span class="text-sm text-gray-900">${row.ratings || 'Not found'}</span>
                    </td>
                    <td class="px-4 py-3">
                        <span class="text-sm text-gray-500">${row.reviews || 'Not found'}</span>
                    </td>
                    <td class="px-4 py-3 max-w-xs">
                        <span class="text-xs text-gray-600 truncate block" title="${row['Best Sellers Ranking'] || 'Not found'}">${truncateText(row['Best Sellers Ranking'], 40)}</span>
                    </td>
                    <td class="px-4 py-3 max-w-xs">
                        <span class="text-xs text-gray-600 truncate block" title="${row.deal_tag || 'Not found'}">${truncateText(row.deal_tag, 30)}</span>
                    </td>
                    <td class="px-4 py-3">
                        <span class="inline-flex px-2 py-1 text-xs font-medium rounded-full ${getStatusBadgeClass(row.stock_status)}">${row.stock_status || 'Not found'}</span>
                    </td>
                    <td class="px-4 py-3">
                        <span class="inline-flex px-2 py-1 text-xs font-medium rounded-full ${getStatusBadgeClass(row.Variation)}">${row.Variation || 'No'}</span>
                    </td>
                    <td class="px-4 py-3 max-w-xs">
                        <span class="text-sm text-gray-600 truncate block" title="${row.buybox_winner || 'N/A'}">${truncateText(row.buybox_winner, 30)}</span>
                    </td>
                    <td class="px-4 py-3">
                        <span class="text-sm text-gray-500 font-mono">${row.time_taken || 'N/A'}</span>
                    </td>
                </tr>
            `).join('');
            
            // Add click handlers for row details
            tbody.querySelectorAll('tr').forEach(tr => {
                tr.addEventListener('click', (e) => {
                    if (e.target.tagName === 'A') return;
                    const index = parseInt(tr.dataset.index);
                    showRowDetails(filteredResults[index]);
                });
            });
        }

        function showRowDetails(row) {
            const modal = document.getElementById('jobModal');
            const content = document.getElementById('modalContent');
            
            content.innerHTML = `
                <div class="grid grid-cols-1 md:grid-cols-2 gap-6">
                    ${Object.entries(row).map(([key, value]) => `
                        <div class="${key === 'Title' || key === 'URL' ? 'md:col-span-2' : ''}">
                            <label class="block text-xs font-medium text-gray-500 mb-1">${key}</label>
                            <div class="text-sm text-gray-900 font-mono break-all ${key === 'URL' ? 'text-primary-600' : ''}">
                                ${key === 'URL' && value ? `<a href="${value}" target="_blank">${value}</a>` : (value || 'N/A')}
                            </div>
                        </div>
                    `).join('')}
                </div>
            `;
            
            modal.classList.remove('hidden');
            modal.classList.add('flex');
        }

        function closeModal() {
            document.getElementById('jobModal').classList.add('hidden');
            document.getElementById('jobModal').classList.remove('flex');
        }

        function filterTable() {
            const search = document.getElementById('searchInput').value.toLowerCase();
            const stockFilter = document.getElementById('stockFilter').value;
            const variationFilter = document.getElementById('variationFilter').value;
            
            filteredResults = allResults.filter(row => {
                const matchesSearch = !search || Object.values(row).some(v => 
                    v && v.toString().toLowerCase().includes(search)
                );
                const matchesStock = !stockFilter || row.stock_status === stockFilter;
                const matchesVariation = !variationFilter || row.Variation === variationFilter;
                
                return matchesSearch && matchesStock && matchesVariation;
            });
            
            currentPage = 1;
            renderTable();
            updatePagination();
        }

        function clearFilters() {
            document.getElementById('searchInput').value = '';
            document.getElementById('stockFilter').value = '';
            document.getElementById('variationFilter').value = '';
            filteredResults = [...allResults];
            currentPage = 1;
            renderTable();
            updatePagination();
        }

        function updatePagination() {
            const pageSize = parseInt(document.getElementById('pageSize').value);
            const totalPages = Math.ceil(filteredResults.length / pageSize);
            const start = (currentPage - 1) * pageSize + 1;
            const end = Math.min(currentPage * pageSize, filteredResults.length);
            
            document.getElementById('paginationInfo').textContent = 
                filteredResults.length > 0 ? `Showing ${start}-${end} of ${filteredResults.length} results` : 'No results';
            
            const controls = document.getElementById('paginationControls');
            controls.innerHTML = '';
            
            if (totalPages <= 1) return;
            
            // Previous button
            const prevBtn = document.createElement('button');
            prevBtn.className = `px-3 py-1.5 rounded-lg text-sm font-medium transition-colors ${currentPage === 1 ? 'text-gray-300 cursor-not-allowed' : 'text-gray-700 hover:bg-gray-100'}`;
            prevBtn.textContent = 'Previous';
            prevBtn.disabled = currentPage === 1;
            prevBtn.onclick = () => { currentPage--; renderTable(); updatePagination(); };
            controls.appendChild(prevBtn);
            
            // Page numbers
            let startPage = Math.max(1, currentPage - 2);
            let endPage = Math.min(totalPages, startPage + 4);
            
            if (endPage - startPage < 4) {
                startPage = Math.max(1, endPage - 4);
            }
            
            for (let i = startPage; i <= endPage; i++) {
                const btn = document.createElement('button');
                btn.className = `w-8 h-8 rounded-lg text-sm font-medium transition-colors ${i === currentPage ? 'bg-primary-600 text-white' : 'text-gray-700 hover:bg-gray-100'}`;
                btn.textContent = i;
                btn.onclick = () => { currentPage = i; renderTable(); updatePagination(); };
                controls.appendChild(btn);
            }
            
            // Next button
            const nextBtn = document.createElement('button');
            nextBtn.className = `px-3 py-1.5 rounded-lg text-sm font-medium transition-colors ${currentPage === totalPages ? 'text-gray-300 cursor-not-allowed' : 'text-gray-700 hover:bg-gray-100'}`;
            nextBtn.textContent = 'Next';
            nextBtn.disabled = currentPage === totalPages;
            nextBtn.onclick = () => { currentPage++; renderTable(); updatePagination(); };
            controls.appendChild(nextBtn);
        }

        function downloadCSV() {
            if (!currentJobId) return;
            downloadJobCsv(currentJobId);
            showToast('Downloading CSV...', 'info');
        }

        // ==========================
        // STATS
        // ==========================
        function updateStats(job) {
            const results = job.results || [];
            const successful = results.filter(r => r.Title !== 'ERROR' && r.Title !== 'Captcha blocked' && r.Title !== 'Sign-in blocked' && r.Title !== 'Not found' && r.Title !== 'Product page content unavailable' && r.Title !== 'Invalid ASIN URL').length;
            const failed = results.length - successful;
            const inStock = results.filter(r => r.stock_status === 'In stock').length;
            const avgTime = results.length > 0 ? results.reduce((sum, r) => sum + parseFloat(r.time_taken?.replace('s', '') || 0), 0) / results.length : 0;
            
            document.getElementById('statSuccess').textContent = successful;
            document.getElementById('statFailed').textContent = failed;
            document.getElementById('statInStock').textContent = inStock;
            document.getElementById('statAvgTime').textContent = `${avgTime.toFixed(1)}s`;
        }

        // ==========================
        // RECENT JOBS
        // ==========================
        async function loadRecentJobs() {
            try {
                const data = await listJobs();
                const container = document.getElementById('recentJobs');
                
                if (data.jobs.length === 0) {
                    container.innerHTML = '<p class="text-sm text-gray-500 text-center py-4">No recent jobs</p>';
                    return;
                }
                
                container.innerHTML = data.jobs.slice(0, 5).map(job => `
                    <button onclick="viewJob('${job.id}')" class="w-full p-3 text-left hover:bg-gray-50 rounded-lg transition-colors border border-gray-100">
                        <div class="flex items-center justify-between">
                            <div>
                                <p class="text-sm font-medium text-gray-900">${job.id.slice(0, 8)}...</p>
                                <p class="text-xs text-gray-500">${job.total_results} results • ${job.status}</p>
                            </div>
                            <span class="px-2 py-0.5 text-xs rounded-full ${job.status === 'Completed' ? 'bg-green-100 text-green-700' : job.status === 'Error' ? 'bg-red-100 text-red-700' : 'bg-yellow-100 text-yellow-700'}">${job.status}</span>
                        </div>
                    </button>
                `).join('');
            } catch (error) {
                console.error('Failed to load recent jobs:', error);
            }
        }

        async function viewJob(jobId) {
            try {
                const job = await getJobStatus(jobId);
                currentJobId = jobId;
                allResults = job.results || [];
                filteredResults = [...allResults];
                currentPage = 1;
                showResults(job);
                updateStats(job);
                closeModal();
            } catch (error) {
                showToast(`Failed to load job: ${error.message}`, 'error');
            }
        }

        async function exportAllJobs() {
            try {
                const data = await listJobs();
                if (data.jobs.length === 0) {
                    showToast('No jobs to export', 'warning');
                    return;
                }
                
                // For simplicity, export the current job
                if (currentJobId) {
                    downloadJobCsv(currentJobId);
                } else {
                    showToast('No active job to export', 'warning');
                }
            } catch (error) {
                showToast(`Export failed: ${error.message}`, 'error');
            }
        }

        // ==========================
        // THEME TOGGLE
        // ==========================
        function toggleTheme() {
            document.documentElement.classList.toggle('dark');
            const icon = document.getElementById('themeIcon');
            if (document.documentElement.classList.contains('dark')) {
                icon.innerHTML = '<path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M12 3v1m0 16v1m9-9h-1M4 12H3m15.364 6.364l-.707-.707M6.343 6.343l-.707-.707m12.728 0l-.707.707M6.343 17.657l-.707.707M16 12a4 4 0 11-8 0 4 4 0 018 0z"/>';
            } else {
                icon.innerHTML = '<path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M20.354 15.354A9 9 0 018.646 3.646 9.003 9.003 0 0012 21a9.003 9.003 0 008.354-5.646z"/>';
            }
        }

        // ==========================
        // INITIALIZATION
        // ==========================
        document.addEventListener('DOMContentLoaded', () => {
            loadRecentJobs();
            
            // Close modal on backdrop click
            document.getElementById('jobModal').addEventListener('click', (e) => {
                if (e.target === e.currentTarget) closeModal();
            });
            
            // Keyboard shortcuts
            document.addEventListener('keydown', (e) => {
                if (e.key === 'Escape') closeModal();
                if (e.ctrlKey && e.key === 'Enter') startScraping();
            });
        });
    </script>
</body>
</html>"""

# ==========================
# SERVE FRONTEND
# ==========================
@app.route('/')
def serve_frontend():
    response = make_response(FRONTEND_HTML)
    response.headers['Content-Type'] = 'text/html; charset=utf-8'
    return response

# ==========================
# CONFIGURATION
# ==========================
ASIN_PATTERN = re.compile(
    r"(?:^|[/])(?:dp|gp/product|gp/aw/d|aw/d|product)[/]([A-Z0-9]{10})"
    r"(?=[/?&#%\s)\]}>|,;]|$)",
    re.IGNORECASE
)

ASIN_BARE_PATTERN = re.compile(
    r"(?<![A-Z0-9])([A-Z0-9]{10})(?![A-Z0-9])",
    re.IGNORECASE
)
ASIN_QUERY_PATTERN = re.compile(
    r"(?:^|[?&#])(?:asin|pd_rd_i|productid)=([A-Z0-9]{10})(?=[&#%]|$)",
    re.IGNORECASE
)
PRICE_PATTERN = re.compile(r"([₹$€£]\s?[\d,]+(?:\.\d{1,2})?)")
RATING_PATTERN = re.compile(r"(\d+(?:\.\d+)?)\s*out of 5", re.IGNORECASE)
COUNT_PATTERN = re.compile(r"([\d,]+)")
BEST_SELLERS_RANK_PATTERN = re.compile(r"#[\d,]+\s+in\s+.*?(?=\s+#\d|$)")
LOW_STOCK_PATTERN = re.compile(r"only\s+\d+\s+left in stock", re.IGNORECASE)
PAGE_NAVIGATION_TIMEOUT_MS = 120000
OUTPUT_COLUMNS = [
    "ASIN",
    "URL",
    "Title",
    "Best Sellers Ranking",
    "ratings",
    "reviews",
    "sales_price",
    "MRP",
    "buybox_winner",
    "deal_tag",
    "stock_status",
    "Variation",
    "Variation Dependencies",
    "time_taken"
]

# ==========================
# GOOGLE SHEETS FUNCTIONS
# ==========================
def get_sheets_client():
    scope = [
        "https://spreadsheets.google.com/feeds",
        "https://www.googleapis.com/auth/drive"
    ]

    creds_data = None

    if os.environ.get("GOOGLE_CREDENTIALS_JSON"):
        creds_data = json.loads(os.environ["GOOGLE_CREDENTIALS_JSON"])

    if creds_data:
        creds_data = dict(creds_data)
        if "private_key" in creds_data:
            creds_data["private_key"] = creds_data["private_key"].replace("\\n", "\n")
        creds = ServiceAccountCredentials.from_json_keyfile_dict(creds_data, scope)
    else:
        creds = ServiceAccountCredentials.from_json_keyfile_name(
            "credentials.json", scope
        )

    return gspread.authorize(creds)


def get_target_worksheet(custom_name=None):
    client = get_sheets_client()

    try:
        spreadsheet = client.open("Amazon Scraper Data")
    except Exception as e:
        raise RuntimeError("Please create 'Amazon Scraper Data' sheet manually and share access") from e

    if custom_name and custom_name.strip():
        sheet_name = custom_name.strip()
        try:
            worksheet = spreadsheet.worksheet(sheet_name)
        except WorksheetNotFound:
            worksheet = spreadsheet.add_worksheet(
                title=sheet_name,
                rows="1000",
                cols="20"
            )
    else:
        existing_titles = {ws.title for ws in spreadsheet.worksheets()}
        run_number = 1
        while f"Run_{run_number}" in existing_titles:
            run_number += 1
        sheet_name = f"Run_{run_number}"
        worksheet = spreadsheet.add_worksheet(
            title=sheet_name,
            rows="1000",
            cols="20"
        )

    current_headers = worksheet.row_values(1)

    if not current_headers:
        worksheet.append_row(OUTPUT_COLUMNS, value_input_option="USER_ENTERED")
    elif current_headers != OUTPUT_COLUMNS:
        worksheet.update([OUTPUT_COLUMNS])

    return worksheet


def append_row_to_sheet(worksheet, row_data):
    worksheet.append_row(
        [row_data.get(column, "") for column in OUTPUT_COLUMNS],
        value_input_option="USER_ENTERED"
    )


# ==========================
# ASIN EXTRACTION HELPERS
# ==========================
def extract_asin_from_url(url):
    """Extract an ASIN from a normal URL, Markdown link, or bare ASIN."""
    decoded_url = (url or "").strip()

    # Handles: [https://www.amazon.in/dp/B08SJ3H6D2](https://www.amazon.in/dp/B08SJ3H6D2)
    markdown_match = re.search(
        r"\[[^\]]*\]\((https?://[^\s)]+)\)",
        decoded_url
    )
    if markdown_match:
        decoded_url = markdown_match.group(1)

    for _ in range(2):
        decoded_url = unquote(decoded_url)

    match = ASIN_PATTERN.search(decoded_url)
    if not match:
        match = ASIN_QUERY_PATTERN.search(decoded_url)

    if match:
        return match.group(1).upper()

    # Fallback for a bare ASIN.
    bare_match = ASIN_BARE_PATTERN.search(decoded_url)
    return bare_match.group(1).upper() if bare_match else None


def clean_amazon_url(url):
    """Remove Markdown/table formatting and return the actual Amazon URL.
    Also converts bare ASINs to full Amazon.in URLs."""
    raw = (url or "").strip()

    # Check if input is a bare ASIN (10 alphanumeric characters)
    bare_asin_match = ASIN_BARE_PATTERN.fullmatch(raw)
    if bare_asin_match:
        return f"https://www.amazon.in/dp/{bare_asin_match.group(1).upper()}"

    markdown_match = re.search(
        r"\[[^\]]*\]\((https?://[^\s)]+)\)",
        raw
    )
    if markdown_match:
        return markdown_match.group(1).strip()

    url_match = re.search(r"(https?://[^\s|<>]+)", raw)
    if url_match:
        return url_match.group(1).rstrip(")]},;")

    return raw


def extract_all_asins_and_urls(text):
    """Extract all ASINs and Amazon URLs from any text format.
    Handles: bare ASINs, full URLs, markdown, comma/space/newline separated, paragraphs."""
    if not text or not text.strip():
        return []

    results = []
    seen = set()

    # 1. Extract markdown links first: [text](url)
    markdown_urls = re.findall(r"\[[^\]]*\]\((https?://[^\s)]+)\)", text)
    for url in markdown_urls:
        clean_url = clean_amazon_url(url)
        if clean_url not in seen:
            seen.add(clean_url)
            results.append(clean_url)

    # 2. Extract full Amazon URLs
    amazon_urls = re.findall(r"(https?://(?:www\.)?amazon\.[a-z.]+/(?:dp|gp/product|gp/aw/d|aw/d|product)/[A-Z0-9]{10}[^\s)]*)", text, re.IGNORECASE)
    for url in amazon_urls:
        clean_url = clean_amazon_url(url.rstrip(")]},;"))
        if clean_url not in seen:
            seen.add(clean_url)
            results.append(clean_url)

    # 3. Extract bare ASINs (10 alphanumeric chars) - must be standalone or separated by delimiters
    bare_asins = re.findall(r"(?<![/=A-Z0-9])([A-Z0-9]{10})(?![A-Z0-9/?&#%=])", text, re.IGNORECASE)
    for asin in bare_asins:
        asin_upper = asin.upper()
        if re.match(r'^[A-Z0-9]{10}$', asin_upper):
            clean_url = f"https://www.amazon.in/dp/{asin_upper}"
            if clean_url not in seen:
                seen.add(clean_url)
                results.append(clean_url)

    # 4. Extract ASINs from query parameters
    query_asins = re.findall(r"(?:[?&#](?:asin|pd_rd_i|productid)=)([A-Z0-9]{10})", text, re.IGNORECASE)
    for asin in query_asins:
        asin_upper = asin.upper()
        clean_url = f"https://www.amazon.in/dp/{asin_upper}"
        if clean_url not in seen:
            seen.add(clean_url)
            results.append(clean_url)

    return results


# ==========================
# SCRAPING HELPERS
# ==========================
def extract_text(page, selectors, timeout=3000):
    for sel in selectors:
        try:
            locator = page.locator(sel).first
            if locator.count() == 0:
                continue
            text = locator.inner_text(timeout=timeout)
            if not text or not text.strip():
                text = locator.text_content(timeout=timeout)
            if text and text.strip():
                return text.strip()
        except:
            continue
    return None


def get_detected_page_asin(page):
    asin_selectors = [
        "#ASIN",
        "input[name='ASIN']",
        "input[name='ASIN.0']",
        "[data-asin]"
    ]

    for sel in asin_selectors:
        try:
            locator = page.locator(sel).first
            if locator.count() == 0:
                continue
            asin = locator.get_attribute("value") or locator.get_attribute("data-asin")
            if asin and re.fullmatch(r"[A-Z0-9]{10}", asin.strip(), re.IGNORECASE):
                return asin.strip().upper()
        except:
            continue

    return extract_asin_from_url(page.url)


def build_not_found_result(url, asin, reason="Not found"):
    return {
        "ASIN": asin or "N/A",
        "URL": url,
        "Title": reason,
        "Best Sellers Ranking": "Not found",
        "ratings": "Not found",
        "reviews": "Not found",
        "sales_price": "Not found",
        "MRP": "Not found",
        "buybox_winner": "Not found",
        "deal_tag": "Not found",
        "stock_status": "Not found",
        "Variation": "No",
        "Variation Dependencies": "Not found"
    }


def detect_page_issue(page):
    current_url = (page.url or "").lower()
    title = ""
    visible_text = ""

    try:
        title = (page.title() or "").lower()
    except:
        pass

    try:
        visible_text = (page.locator("body").inner_text(timeout=2000) or "").lower()
    except:
        pass

    captcha_selectors = [
        "input#captchacharacters",
        "form[action*='validateCaptcha']",
        "img[alt*='captcha']"
    ]
    for sel in captcha_selectors:
        try:
            if page.locator(sel).count() > 0:
                return "captcha"
        except:
            pass

    if any(token in current_url for token in ["validatecaptcha", "/errors/captcha", "/ap/cvf"]):
        return "captcha"

    sign_in_selectors = [
        "form[name='signIn']",
        "#ap_email",
        "input[name='email']",
        "#ap_password"
    ]
    for sel in sign_in_selectors:
        try:
            if page.locator(sel).count() > 0:
                return "sign_in_required"
        except:
            pass

    if "/ap/signin" in current_url or "amazon sign in" in title:
        return "sign_in_required"

    not_found_markers = [
        "dogs of amazon",
        "sorry! we couldn't find that page",
        "looking for something?"
    ]
    if any(marker in visible_text for marker in not_found_markers):
        return "page_not_found"

    return None


def extract_price(page):
    price_selectors = [
        "#corePriceDisplay_desktop_feature_div .apex-pricetopay-value .a-offscreen",
        "#corePrice_feature_div .apex-pricetopay-value .a-offscreen",
        "#corePriceDisplay_desktop_feature_div .priceToPay .a-offscreen",
        "#corePrice_feature_div .priceToPay .a-offscreen",
        "#corePriceDisplay_desktop_feature_div .apexPriceToPay .a-offscreen",
        "#corePrice_feature_div .apexPriceToPay .a-offscreen",
        ".priceToPay .a-offscreen",
        "#corePriceDisplay_desktop_feature_div .a-price:not(.a-text-price):not(.basisPrice) .a-offscreen",
        "#corePrice_feature_div .a-price:not(.a-text-price):not(.basisPrice) .a-offscreen",
        "#apex_desktop .a-price:not(.a-text-price):not(.basisPrice) .a-offscreen",
        "#priceblock_ourprice",
        "#priceblock_dealprice",
        "#priceblock_saleprice"
    ]

    for sel in price_selectors:
        try:
            locator = page.locator(sel).first
            if locator.count() == 0:
                continue
            text = (locator.text_content(timeout=3000) or "").strip()
            if not text:
                continue
            match = PRICE_PATTERN.search(text)
            if match:
                return match.group(1)
            if any(char.isdigit() for char in text):
                return text
        except:
            continue

    return "NOT FOUND"


def extract_mrp(page):
    mrp_pattern = re.compile(
        r"(?:M\.?\s*R\.?\s*P\.?|List Price)\s*:?\s*([₹$€£]\s?[\d,]+(?:\.\d{1,2})?)",
        re.IGNORECASE
    )

    mrp_selectors = [
        "#corePriceDisplay_desktop_feature_div .apex-basisprice-value .a-offscreen",
        "#corePrice_feature_div .apex-basisprice-value .a-offscreen",
        "#apex_desktop .apex-basisprice-value .a-offscreen",
        ".basisPrice .a-offscreen",
        "#corePriceDisplay_desktop_feature_div .basisPrice .a-offscreen",
        "#corePrice_feature_div .basisPrice .a-offscreen",
        "#corePriceDisplay_desktop_feature_div .a-price.a-text-price .a-offscreen",
        "#corePrice_feature_div .a-price.a-text-price .a-offscreen",
        ".priceBlockStrikePriceString"
    ]

    for sel in mrp_selectors:
        try:
            locator = page.locator(sel)
            count = locator.count()
            for i in range(min(count, 5)):
                text = (locator.nth(i).text_content(timeout=3000) or "").strip()
                if not text:
                    continue
                lowered = text.lower()
                if "/" in lowered or "count" in lowered or "unit" in lowered:
                    continue
                match = PRICE_PATTERN.search(text)
                if match:
                    return match.group(1)
        except:
            continue

    labeled_mrp_selectors = [
        "#corePriceDisplay_desktop_feature_div",
        "#corePrice_feature_div",
        "#apex_desktop",
        "body"
    ]

    for sel in labeled_mrp_selectors:
        try:
            text = (page.locator(sel).first.inner_text(timeout=3000) or "").strip()
            if not text:
                continue
            match = mrp_pattern.search(" ".join(text.split()))
            if match:
                return match.group(1)
        except:
            continue

    return "Not found"


def extract_deal_tag(page):
    deal_selectors = [
        ".dealBadgeTextColor",
        "#dealBadge_feature_div",
        ".promoPriceBlockMessage",
        "[data-cy='dealBadge']",
        ".a-badge-label-inner",
        "#dealBadge_feature_div .a-badge-text",
        ".lightningDealBadge",
        "[data-testid='deal-badge']",
        ".deal-badge-text",
        "#promoPriceBlock .promoPriceBlockMessage",
        ".a-badge-text",
        "[data-asin] .dealBadgeTextColor"
    ]

    allowed_keywords = [
        "limited time deal",
        "mega deal",
        "deal of the day",
        "prime day deal",
        "deal",
        "ends in",
        "ends ",
        "great indian festival",
        "great indian sale",
        "festival deal",
        "festival offer",
        "special festival",
        "diwali deal",
        "diwali offer",
        "holiday deal",
        "festive deal",
        "festive offer"
    ]

    blocked_patterns = [
        r"^-\d+%$",
        r"^save\s*[₹$€£]?\s*\d",
        r"^\d+%\s*off$"
    ]

    for sel in deal_selectors:
        try:
            locator = page.locator(sel)
            count = locator.count()
            for i in range(min(count, 5)):
                raw_text = (locator.nth(i).inner_text(timeout=2000) or "").strip()
                if not raw_text:
                    raw_text = (locator.nth(i).text_content(timeout=2000) or "").strip()
                if not raw_text:
                    continue

                normalized = " ".join(raw_text.split())
                lowered = normalized.lower()

                if any(re.fullmatch(pattern, lowered) for pattern in blocked_patterns):
                    continue

                if any(keyword in lowered for keyword in allowed_keywords):
                    return normalized
        except:
            continue

    return "Not found"


def extract_rating(page):
    rating_selectors = [
        "span[data-hook='rating-out-of-text']",
        "#averageCustomerReviews .a-icon-alt",
        "#acrPopover"
    ]

    for sel in rating_selectors:
        text = extract_text(page, [sel], timeout=2000)
        if not text:
            continue
        match = RATING_PATTERN.search(text)
        if match:
            return f"{match.group(1)} out of 5"

    visible_text = ""
    try:
        visible_text = page.locator("body").inner_text(timeout=2000) or ""
    except:
        pass

    if "no customer reviews" in visible_text.lower():
        return "0 out of 5"

    return "Not found"


def extract_review_count(page):
    review_selectors = [
        "#acrCustomerReviewText",
        "span[data-hook='total-review-count']",
        "#averageCustomerReviews"
    ]

    for sel in review_selectors:
        text = extract_text(page, [sel], timeout=2000)
        if not text:
            continue
        match = COUNT_PATTERN.search(text.replace("(", "").replace(")", ""))
        if match:
            return match.group(1)

    visible_text = ""
    try:
        visible_text = page.locator("body").inner_text(timeout=2000) or ""
    except:
        pass

    if "no customer reviews" in visible_text.lower():
        return "0"

    return "Not found"


def extract_stock_status(availability_text):
    normalized = " ".join((availability_text or "").split())
    lowered = normalized.lower()

    low_stock_match = LOW_STOCK_PATTERN.search(normalized)
    if low_stock_match:
        return low_stock_match.group(0)

    if any(keyword in lowered for keyword in ["currently unavailable", "temporarily out of stock", "out of stock"]):
        return "Currently unavailable"

    if "in stock" in lowered:
        return "In stock"

    return "Not found"


def extract_best_sellers_ranking(page):
    rank_selectors = [
        "tr:has(th:has-text('Best Sellers Rank')) td",
        "li:has-text('Best Sellers Rank')",
        "#prodDetails tr:has(th:has-text('Best Sellers Rank')) td"
    ]

    for sel in rank_selectors:
        rank_text = extract_text(page, [sel], timeout=2500)
        if not rank_text:
            continue

        normalized = " ".join(rank_text.split())
        matches = BEST_SELLERS_RANK_PATTERN.findall(normalized)
        cleaned_matches = []

        for match in matches:
            cleaned = re.sub(r"\s*\(See Top 100.*?\)", "", " ".join(match.split())).strip()
            if cleaned:
                cleaned_matches.append((match, cleaned))

        for original, cleaned in cleaned_matches[1:]:
            if "see top 100" not in original.lower():
                return cleaned

        if cleaned_matches:
            original, cleaned = cleaned_matches[0]
            if "see top 100" not in original.lower():
                return cleaned

    return "Not found"


def create_scrape_page(browser):
    page = browser.new_page(
        user_agent=(
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) "
            "Chrome/123.0.0.0 Safari/537.36"
        ),
        viewport={"width": 1366, "height": 768},
        locale="en-IN"
    )

    page.add_init_script("""
    Object.defineProperty(navigator, 'webdriver', {
        get: () => undefined
    });
    Object.defineProperty(navigator, 'languages', {
        get: () => ['en-IN', 'en']
    });
    Object.defineProperty(navigator, 'plugins', {
        get: () => [1, 2, 3, 4, 5]
    });
    """)

    # Additional stealth: hide automation indicators
    page.add_init_script("""
    delete window.cdc_adoQpoasnfa76pfcZLmcfl_Array;
    delete window.cdc_adoQpoasnfa76pfcZLmcfl_Promise;
    delete window.cdc_adoQpoasnfa76pfcZLmcfl_Symbol;
    """)

    return page


# ==========================
# VARIANT EXTRACTION
# ==========================
def get_all_variants(page):
    try:
        elements = page.locator("[data-asin]")
        variant_asins = set()

        for i in range(elements.count()):
            asin = elements.nth(i).get_attribute("data-asin")
            if asin and len(asin) == 10:
                variant_asins.add(asin)

        return list(variant_asins)
    except:
        return []


def extract_variation_info(page):
    """Extract variation information from the product page.
    Returns tuple: (has_variation: bool, variation_types: list)"""
    variation_types = []
    has_variation = False

    try:
        # Method 1: Extract from twister state data (modern Amazon pages)
        twister_scripts = page.locator("script[type='a-state'][data-a-state*='twister']")
        for i in range(twister_scripts.count()):
            try:
                script = twister_scripts.nth(i)
                state_data = script.get_attribute("data-a-state")
                if state_data and "desktop-twister-sort-filter-data" in state_data:
                    inner_html = script.inner_text(timeout=2000)
                    import json
                    data = json.loads(inner_html)
                    if "sortedDimValuesForAllDims" in data:
                        dims = data["sortedDimValuesForAllDims"]
                        for dim_key, dim_values in dims.items():
                            if dim_values and len(dim_values) > 1:
                                dim_name = dim_key.replace("_name", "").replace("_", " ").title()
                                if "color" in dim_key.lower() or "colour" in dim_key.lower():
                                    variation_types.append("Colour")
                                elif "size" in dim_key.lower():
                                    variation_types.append("Size")
                                elif "style" in dim_key.lower():
                                    variation_types.append("Style")
                                elif "pattern" in dim_key.lower():
                                    variation_types.append("Pattern")
                                elif "material" in dim_key.lower():
                                    variation_types.append("Material")
                                elif "capacity" in dim_key.lower():
                                    variation_types.append("Capacity")
                                elif "fabric" in dim_key.lower():
                                    variation_types.append("Fabric")
                                else:
                                    variation_types.append(dim_name)
                                has_variation = True
            except:
                continue

        # Method 2: Common variation selectors on Amazon (legacy)
        if not has_variation:
            variation_selectors = [
                "#variation_color_name",
                "#variation_size_name",
                "#variation_style_name",
                "#variation_pattern_name",
                "#variation_material_name",
                "#variation_hardware_name",
                "#variation_capacity_name",
                "#variation_fabric_name",
                "[id^='variation_']"
            ]

            for sel in variation_selectors:
                try:
                    locator = page.locator(sel)
                    count = locator.count()
                    if count > 0:
                        label_text = ""
                        parent = locator.locator("xpath=..")
                        try:
                            label_text = parent.locator("span.a-text-bold, span.a-declarative, label, .a-form-label").first.inner_text(timeout=1000)
                        except:
                            pass

                        if "color" in sel.lower() or "color" in label_text.lower():
                            variation_types.append("Colour")
                        elif "size" in sel.lower() or "size" in label_text.lower():
                            variation_types.append("Size")
                        elif "style" in sel.lower() or "style" in label_text.lower():
                            variation_types.append("Style")
                        elif "pattern" in sel.lower() or "pattern" in label_text.lower():
                            variation_types.append("Pattern")
                        elif "material" in sel.lower() or "material" in label_text.lower():
                            variation_types.append("Material")
                        elif "capacity" in sel.lower() or "capacity" in label_text.lower():
                            variation_types.append("Capacity")
                        elif "fabric" in sel.lower() or "fabric" in label_text.lower():
                            variation_types.append("Fabric")
                        elif "hardware" in sel.lower() or "hardware" in label_text.lower():
                            variation_types.append("Hardware")
                        else:
                            match = re.search(r"variation_(\w+)_name", sel)
                            if match:
                                variation_types.append(match.group(1).capitalize())
                            else:
                                variation_types.append("Other")

                        has_variation = True
                except:
                    continue

        # Method 3: Check for dimension-based dropdowns
        if not has_variation:
            try:
                dropdown_options = page.locator("select[name*='variation'], select[id*='variation']")
                for i in range(dropdown_options.count()):
                    select = dropdown_options.nth(i)
                    options_count = select.locator("option").count()
                    if options_count > 1:
                        label_text = ""
                        try:
                            label_text = select.locator("xpath=preceding-sibling::span[1] | xpath=preceding-sibling::label[1]").first.inner_text(timeout=1000)
                        except:
                            pass

                        if "color" in label_text.lower() or "colour" in label_text.lower():
                            variation_types.append("Colour")
                        elif "size" in label_text.lower():
                            variation_types.append("Size")
                        elif "style" in label_text.lower():
                            variation_types.append("Style")
                        else:
                            variation_types.append("Option")
                        has_variation = True
            except:
                pass

        # Method 4: Check for color swatches
        if not has_variation:
            try:
                color_swatches = page.locator("#variation_color_name .a-button, #variation_color_name li, .a-color-swatch")
                if color_swatches.count() > 1:
                    variation_types.append("Colour")
                    has_variation = True
            except:
                pass

        # Method 5: Check for visible labels (Colour:, Size:, etc.) with associated swatches/buttons
        if not has_variation:
            try:
                for label_text in ["Colour:", "Color:", "Size:", "Style:", "Pattern:"]:
                    labels = page.locator(f"text={label_text}")
                    if labels.count() > 0:
                        parent = labels.first.locator("xpath=..")
                        buttons = parent.locator(".a-button, button, [role='button']")
                        if buttons.count() > 1:
                            clean_label = label_text.rstrip(":")
                            if "color" in clean_label.lower() or "colour" in clean_label.lower():
                                variation_types.append("Colour")
                            elif "size" in clean_label.lower():
                                variation_types.append("Size")
                            elif "style" in clean_label.lower():
                                variation_types.append("Style")
                            elif "pattern" in clean_label.lower():
                                variation_types.append("Pattern")
                            has_variation = True
            except:
                pass

    except Exception as e:
        pass

    # Remove duplicates while preserving order
    seen = set()
    unique_types = []
    for t in variation_types:
        if t not in seen:
            seen.add(t)
            unique_types.append(t)

    variation_str = ", ".join(unique_types) if unique_types else "Not found"
    return "Yes" if has_variation else "No", variation_str


# ==========================
# SINGLE SCRAPE FUNCTION
# ==========================
def scrape_single(page, url):
    original_asin = extract_asin_from_url(url)

    # Retry logic for navigation
    max_retries = 3
    for attempt in range(max_retries):
        try:
            page.goto(url, timeout=PAGE_NAVIGATION_TIMEOUT_MS, wait_until="domcontentloaded")
            page.wait_for_load_state("domcontentloaded", timeout=PAGE_NAVIGATION_TIMEOUT_MS)
            break
        except Exception as e:
            if attempt == max_retries - 1:
                raise
            time.sleep(5 * (attempt + 1))  # Exponential backoff: 5s, 10s, 15s

        issue = detect_page_issue(page)
        if issue == "captcha":
            return build_not_found_result(url, original_asin, "Captcha blocked")
        if issue == "sign_in_required":
            return build_not_found_result(url, original_asin, "Sign-in blocked")
        if issue == "page_not_found":
            return build_not_found_result(url, original_asin)

        try:
            # ✅ Human-like wait
            page.wait_for_timeout(random.randint(800, 2000))
            product_title = page.locator("#productTitle").first
            try:
                product_loaded = bool(
                    product_title.count() > 0
                    and product_title.is_visible()
                    and (product_title.inner_text(timeout=1000) or "").strip()
                )
            except Exception:
                product_loaded = False
            if not product_loaded:
                retry_separator = "&" if "?" in url else "?"
                retry_url = f"{url}{retry_separator}_scrape_retry={random.randint(10000, 999999)}"
                page.goto(
                    retry_url,
                    timeout=PAGE_NAVIGATION_TIMEOUT_MS,
                    wait_until="domcontentloaded"
                )
                page.wait_for_load_state("domcontentloaded", timeout=PAGE_NAVIGATION_TIMEOUT_MS)
                page.wait_for_timeout(1500)

            detected_asin = get_detected_page_asin(page)
            if not original_asin:
                original_asin = detected_asin
            if not original_asin:
                return build_not_found_result(url, None, "Invalid ASIN URL")
            if detected_asin and detected_asin != original_asin:
                return build_not_found_result(url, original_asin)

            current_url = page.url
            current_asin = extract_asin_from_url(current_url)
            if detected_asin is None and current_asin and current_asin != original_asin:
                return build_not_found_result(url, original_asin)

            # 👇 HUMAN SCROLL
            for _ in range(random.randint(2, 4)):
                page.mouse.wheel(0, random.randint(500, 1200))
                time.sleep(random.uniform(0.3, 0.8))

            # TITLE
            title = extract_text(page, ["#productTitle", "#title", "h1.a-size-large"])
            if not title:
                for _ in range(2):
                    retry_separator = "&" if "?" in url else "?"
                    retry_url = f"{url}{retry_separator}_scrape_retry={random.randint(10000, 999999)}"
                    page.goto(
                        retry_url,
                        timeout=PAGE_NAVIGATION_TIMEOUT_MS,
                        wait_until="domcontentloaded"
                    )
                    page.wait_for_load_state("domcontentloaded", timeout=PAGE_NAVIGATION_TIMEOUT_MS)
                    page.wait_for_timeout(1500)
                    title = extract_text(page, ["#productTitle", "#title", "h1.a-size-large"])
                    if title:
                        break
            if not title:
                return build_not_found_result(
                    url,
                    original_asin,
                    "Product page content unavailable"
                )

            # ✅ FINAL ASIN VALIDATION
            final_page_asin = get_detected_page_asin(page)
            if final_page_asin and final_page_asin != original_asin:
                return build_not_found_result(url, original_asin)

            availability = ""
            try:
                availability = (page.locator("#availability").inner_text(timeout=3000) or "").strip()
            except:
                try:
                    availability = (page.locator("#availability").text_content(timeout=3000) or "").strip()
                except:
                    pass

            stock_status = extract_stock_status(availability)

            if stock_status == "Currently unavailable":
                price = "Not found"
                mrp = "Not found"
            else:
                price = extract_price(page)
                mrp = extract_mrp(page)

            best_sellers_ranking = extract_best_sellers_ranking(page)
            rating = extract_rating(page)
            reviews = extract_review_count(page)

            deal_tag = extract_deal_tag(page)

            # SELLER
            seller = extract_text(
                page,
                [
                    "#sellerProfileTriggerId",
                    "#merchant-info",
                    "#buyboxTabularTruncate-1 .tabular-buybox-text",
                    "#bylineInfo"
                ]
            ) or "N/A"

            # VARIATION EXTRACTION
            variation, variation_deps = extract_variation_info(page)

            return {
                "ASIN": original_asin,
                "URL": url,
                "Title": title,
                "Best Sellers Ranking": best_sellers_ranking,
                "ratings": rating,
                "reviews": reviews,
                "sales_price": price,
                "MRP": mrp,
                "buybox_winner": seller,
                "deal_tag": deal_tag,
                "stock_status": stock_status,
                "Variation": variation,
                "Variation Dependencies": variation_deps
            }

        except Exception as e:
            return {
                "ASIN": "N/A",
                "URL": url,
                "Title": "ERROR",
                "Best Sellers Ranking": "ERROR",
                "ratings": "ERROR",
                "reviews": "ERROR",
                "sales_price": "ERROR",
                "MRP": "ERROR",
                "buybox_winner": str(e),
                "deal_tag": "ERROR",
                "stock_status": "ERROR",
                "Variation": "No",
                "Variation Dependencies": "Not found"
            }


# ==========================
# MAIN SCRAPER (BACKGROUND JOB)
# ==========================
def scrape_amazon_job(job_id, urls, custom_sheet_name=None):
    """Background job for scraping"""
    all_data = []
    total = len(urls)
    worksheet = None
    worksheet_title = None
    uploaded_rows = 0
    sheet_sync_error = None

    try:
        worksheet = get_target_worksheet(custom_sheet_name)
        worksheet_title = worksheet.title
        jobs[job_id]["sheets_status"] = f"☁️ Auto-syncing to Google Sheets: {worksheet_title}"
    except Exception as e:
        sheet_sync_error = str(e)
        jobs[job_id]["sheets_status"] = f"⚠️ Google Sheets sync unavailable: {e}"

    try:
        with sync_playwright() as p:
            # Proxy support via environment variable
            # Format: http://username:password@proxy_ip:port
            proxy_url = os.environ.get("PROXY_URL")
            proxy_config = {"server": proxy_url} if proxy_url else None
            
            launch_args = [
                "--disable-blink-features=AutomationControlled",
                "--no-sandbox",
                "--disable-dev-shm-usage",
                "--disable-gpu",
                "--disable-web-security",
                "--disable-features=IsolateOrigins,site-per-process",
                "--disable-site-isolation-trials",
            ]
            
            browser = p.chromium.launch(
                headless=True,
                proxy=proxy_config,
                args=launch_args
            )

            pool_size = max(1, min(3, total))
            pages = [create_scrape_page(browser) for _ in range(pool_size)]

            for i, url in enumerate(urls):
                if jobs[job_id].get("cancelled", False):
                    break

                page = pages[i % len(pages)]

                jobs[job_id]["status"] = f"Scraping {i+1}/{total}"
                jobs[job_id]["progress"] = int((i / total) * 100)

                scrape_start = time.perf_counter()
                data = scrape_single(page, url)
                data["time_taken"] = f"{time.perf_counter() - scrape_start:.2f}s"
                all_data.append(data)

                if worksheet:
                    try:
                        append_row_to_sheet(worksheet, data)
                        uploaded_rows += 1
                        jobs[job_id]["sheets_status"] = f"☁️ Synced {uploaded_rows}/{total} rows to Google Sheets: {worksheet_title}"
                    except Exception as e:
                        sheet_sync_error = str(e)
                        worksheet = None
                        jobs[job_id]["sheets_status"] = f"⚠️ Google Sheets sync stopped after {uploaded_rows} rows: {e}"

                jobs[job_id]["progress"] = int(((i + 1) / total) * 100)
                jobs[job_id]["results"] = all_data

                if (i + 1) % 15 == 0 and i + 1 < total:
                    old_pages = pages
                    pages = [create_scrape_page(browser) for _ in range(pool_size)]
                    for old_page in old_pages:
                        try:
                            old_page.close()
                        except:
                            pass

                time.sleep(random.uniform(3.0, 5.0))

            for page in pages:
                try:
                    page.close()
                except:
                    pass

            browser.close()

    except Exception as e:
        jobs[job_id]["error"] = str(e)
        jobs[job_id]["status"] = "Error"

    jobs[job_id]["sheet_sync_title"] = worksheet_title
    jobs[job_id]["sheet_rows_uploaded"] = uploaded_rows
    jobs[job_id]["sheet_sync_error"] = sheet_sync_error

    if not jobs[job_id].get("cancelled", False):
        jobs[job_id]["status"] = "Completed"
        jobs[job_id]["progress"] = 100

    return pd.DataFrame(all_data, columns=OUTPUT_COLUMNS)


# ==========================
# API ROUTES
# ==========================
@app.route("/api/health", methods=["GET"])
def health_check():
    return jsonify({"status": "ok", "message": "Amazon Scraper API is running"})


@app.route("/api/extract-asins", methods=["POST"])
def extract_asins():
    """Extract ASINs from input text"""
    data = request.get_json()
    text = data.get("text", "")
    urls = extract_all_asins_and_urls(text)
    return jsonify({"urls": urls, "count": len(urls)})


@app.route("/api/scrape", methods=["POST"])
def start_scrape():
    """Start a new scraping job"""
    data = request.get_json()
    text = data.get("text", "")
    sheet_name = data.get("sheet_name", "")

    urls = extract_all_asins_and_urls(text)

    if not urls:
        return jsonify({"error": "No valid URLs or ASINs found"}), 400

    job_id = str(uuid.uuid4())
    jobs[job_id] = {
        "id": job_id,
        "status": "Starting",
        "progress": 0,
        "results": [],
        "sheets_status": "",
        "sheet_sync_title": None,
        "sheet_rows_uploaded": 0,
        "sheet_sync_error": None,
        "cancelled": False,
        "created_at": time.time()
    }

    # Start background job
    thread = threading.Thread(target=scrape_amazon_job, args=(job_id, urls, sheet_name))
    thread.daemon = True
    thread.start()

    return jsonify({"job_id": job_id, "message": "Scraping started", "total_urls": len(urls)})


@app.route("/api/job/<job_id>", methods=["GET"])
def get_job_status(job_id):
    """Get job status and results"""
    if job_id not in jobs:
        return jsonify({"error": "Job not found"}), 404

    job = jobs[job_id]
    return jsonify({
        "id": job["id"],
        "status": job["status"],
        "progress": job["progress"],
        "results": job["results"],
        "sheets_status": job["sheets_status"],
        "sheet_sync_title": job["sheet_sync_title"],
        "sheet_rows_uploaded": job["sheet_rows_uploaded"],
        "sheet_sync_error": job["sheet_sync_error"],
        "total": len(job["results"])
    })


@app.route("/api/job/<job_id>/cancel", methods=["POST"])
def cancel_job(job_id):
    """Cancel a running job"""
    if job_id not in jobs:
        return jsonify({"error": "Job not found"}), 404

    jobs[job_id]["cancelled"] = True
    jobs[job_id]["status"] = "Cancelled"
    return jsonify({"message": "Job cancelled"})


@app.route("/api/job/<job_id>/download", methods=["GET"])
def download_results(job_id):
    """Download results as CSV"""
    if job_id not in jobs:
        return jsonify({"error": "Job not found"}), 404

    job = jobs[job_id]
    if not job["results"]:
        return jsonify({"error": "No results available"}), 404

    df = pd.DataFrame(job["results"], columns=OUTPUT_COLUMNS)
    csv_buffer = io.StringIO()
    df.to_csv(csv_buffer, index=False)
    csv_buffer.seek(0)

    return send_file(
        io.BytesIO(csv_buffer.getvalue().encode()),
        mimetype="text/csv",
        as_attachment=True,
        download_name="amazon_products.csv"
    )


@app.route("/api/jobs", methods=["GET"])
def list_jobs():
    """List all jobs"""
    job_list = []
    for job_id, job in jobs.items():
        job_list.append({
            "id": job["id"],
            "status": job["status"],
            "progress": job["progress"],
            "total_results": len(job["results"]),
            "created_at": job["created_at"]
        })
    return jsonify({"jobs": sorted(job_list, key=lambda x: x["created_at"], reverse=True)})


if __name__ == "__main__":
    # Install playwright browsers if needed
    import subprocess
    try:
        subprocess.run(["playwright", "install", "chromium"], check=False, capture_output=True)
    except:
        pass

    app.run(host="0.0.0.0", port=5000, debug=False, use_reloader=False)