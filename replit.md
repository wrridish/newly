# Discord Invite Tracking Bot

## Overview

This is a Discord bot built with Python and discord.py that provides comprehensive invite tracking, giveaway management, and server administration tools for Discord servers. The bot tracks member invitations, manages giveaway events, and provides detailed analytics on server growth and member engagement. It's designed to help Discord server administrators understand how members are joining their communities and reward active inviters.

## User Preferences

Preferred communication style: Simple, everyday language.

## System Architecture

### Backend Architecture
- **Language**: Python 3.x with discord.py framework
- **Architecture Pattern**: Event-driven bot with modular command structure using Discord slash commands
- **Bot Framework**: Discord.py with full intents for comprehensive server monitoring and member tracking
- **Database Layer**: Custom SQLite wrapper class with threading locks for concurrent access safety
- **Deployment**: Flask-based keep-alive server designed for hosting on platforms like Replit

### Core Design Decisions

**Event-Driven Invite Tracking**: The bot implements sophisticated invite tracking by maintaining invite caches and comparing Discord invite statistics before and after member joins. This approach handles the complexity of Discord's invite system where multiple invites can exist simultaneously.

**Threaded Database Access**: The Database class uses threading locks to ensure data consistency when multiple operations access SQLite concurrently. This prevents race conditions during high-activity periods when multiple users join simultaneously.

**Configuration-Driven UI**: Colors, emojis, and message templates are centralized in configuration dictionaries (COLORS and EMOJIS), allowing easy theming and consistent visual presentation across all bot interactions.

**Stateless Command Design**: Each command operates independently without maintaining session state, making the bot resilient to restarts and suitable for cloud hosting environments.

### Database Schema
- **user_invites**: Tracks invite statistics per user per guild (total, left, fake, bonus, claimed invites)
- **invite_codes**: Stores Discord invite codes with metadata (creator, usage counts, creation timestamps)
- **invite_relationships**: Records who invited whom with join timestamps for detailed analytics
- **giveaways**: Manages giveaway events with participant tracking and winner selection

### Bot Event System
- **Member Join Events**: Automatically tracks invite usage and updates statistics
- **Invite Create/Delete Events**: Maintains synchronized invite cache for accurate tracking
- **Message Events**: Handles command processing and automated responses
- **Error Handling**: Global error handler prevents bot crashes and logs issues for debugging

## External Dependencies

### Core Dependencies
- **Discord.py**: Primary bot framework for Discord API interaction and event handling
- **SQLite3**: Built-in Python database for local data persistence with ACID compliance
- **Flask**: Lightweight web server for keep-alive functionality on hosting platforms like Replit
- **Threading**: Python standard library for concurrent database access management

### Environment Configuration
- **DISCORD_TOKEN**: Required environment variable for bot authentication with Discord API
- **Replit Integration**: Keep-alive server runs on port 5000 to maintain bot uptime on cloud platforms

### Discord API Integration
- **Full Intents**: Bot requires privileged intents for member tracking, message content, and server management
- **Slash Commands**: Modern Discord command interface for better user experience
- **Webhook Support**: For advanced logging and notification features