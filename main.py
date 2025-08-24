
import os
import discord
from discord.ext import commands, tasks
from discord import app_commands
import asyncio
import random
from datetime import datetime, timezone, timedelta
from database import Database
from keep_alive import keep_alive

# Start keep-alive server for Replit
keep_alive()

intents = discord.Intents.all()
bot = commands.Bot(command_prefix='!', intents=intents, help_command=None)
db = Database()

# Check for Discord token
DISCORD_TOKEN = os.getenv('DISCORD_TOKEN') or 'MTQwOTExNjA3NjAyODk4OTU1MA.G9Vg0T.KuZTgvtT1Cmvr9oFSzYCjcSoeiESiaqRdAI6n4'
if not DISCORD_TOKEN:
    print("ERROR: DISCORD_TOKEN environment variable not set!")
    print("Please set your Discord bot token in the Secrets tab.")
    exit(1)

# Global error handler to prevent crashes
@bot.event
async def on_error(event, *args, **kwargs):
    print(f"Bot error in {event}: {args}")
    # Don't crash the bot, just log the error

COLORS = {
    'red': 0xFF0000,  # Changed to proper red hex for mod logs
    'green': 0x00FF7F,
    'blue': 0x5865F2,
    'yellow': 0xFFD700,
    'purple': 0x800080,
    'pink': 0xFF69B4,
    'orange': 0xFFAA00
}

EMOJIS = {
    'wave': '👋',
    'trophy': '🏆',
    'party': '🎉',
    'chart': '📊',
    'arrow_up': '⬆️',
    'arrow_down': '⬇️',
    'gift': '🎁',
    'tada': '🎊',
    'ticket': '🎫',
    'check': '✅',
    'cross': '❌',
    'warning': '⚠️'
}

TICKET_CHANNEL_ID = 1384085106561515560  # Your ticket channel ID

# Available commands for permission management
AVAILABLE_COMMANDS = [
    'invites', 'claimcheck', 'addclaims', 'removeclaims', 'leaderboard', 'syncinvites',
    'promote', 'demote', 'setstafflog', 'testwelcome',
    'gcreate', 'glist', 'gend', 'greroll', 'ping',
    'setwelcome', 'setmodlogs', 'addcmdperm', 'removecmdperm', 'listcmdperm'
]

# Invite cache for tracking
invite_cache = {}

# Track processed member joins to prevent duplicates
processed_joins = set()

async def check_command_permission(interaction: discord.Interaction, command_name: str) -> bool:
    """Check if user has permission to use a command based on role permissions"""
    # Server owner always has permission
    if interaction.user == interaction.guild.owner:
        return True

    # Get user's role IDs
    user_role_ids = [role.id for role in interaction.user.roles]

    # Check if any role has permission for this command
    has_permission = await db.check_role_permission(interaction.guild.id, user_role_ids, command_name)

    # If no specific permissions are set, fall back to default Discord permissions
    if not has_permission:
        command_permissions = await db.get_command_permissions(interaction.guild.id, command_name)
        if not command_permissions:  # No permissions set, use defaults
            return True

    return has_permission

async def cache_invites(guild):
    """Cache current invites for a guild"""
    try:
        invites = await guild.invites()
        invite_cache[guild.id] = {invite.code: invite.uses for invite in invites}
        # Also update database
        for invite in invites:
            inviter_id = invite.inviter.id if invite.inviter else None
            await db.upsert_invite_code(invite.code, invite.guild.id, inviter_id, invite.uses, invite.max_uses)
    except Exception as e:
        print(f"Error caching invites for {guild.name}: {e}")
        invite_cache[guild.id] = {}

# --- GIVEAWAY MODAL ---
class GiveawayModal(discord.ui.Modal, title='Create Giveaway'):
    def __init__(self):
        super().__init__()

    duration = discord.ui.TextInput(
        label='Duration',
        placeholder='Ex: 10 minutes',
        max_length=20,
        required=True
    )

    winners = discord.ui.TextInput(
        label='Number Of Winners',
        placeholder='1',
        max_length=2,
        required=True
    )

    prize = discord.ui.TextInput(
        label='Prize',
        placeholder='What are you giving away?',
        max_length=100,
        required=True
    )

    description = discord.ui.TextInput(
        label='Description',
        placeholder='Optional description for the giveaway',
        max_length=500,
        required=False,
        style=discord.TextStyle.paragraph
    )

    async def on_submit(self, interaction: discord.Interaction):
        try:
            # Parse duration - support various formats
            duration_str = self.duration.value.lower().strip()
            end_time = None

            # Try to parse different duration formats
            total_seconds = 0
            
            if 'hour' in duration_str or duration_str.endswith('h'):
                # Extract number from string like "2 hours" or "2h"
                import re
                match = re.search(r'(\d+)', duration_str)
                if match:
                    hours = int(match.group(1))
                    total_seconds = hours * 3600
                    end_time = datetime.now(timezone.utc) + timedelta(hours=hours)
            elif 'minute' in duration_str or duration_str.endswith('m'):
                # Extract number from string like "30 minutes" or "30m"
                import re
                match = re.search(r'(\d+)', duration_str)
                if match:
                    minutes = int(match.group(1))
                    total_seconds = minutes * 60
                    end_time = datetime.now(timezone.utc) + timedelta(minutes=minutes)
            elif 'day' in duration_str or duration_str.endswith('d'):
                # Extract number from string like "2 days" or "2d"
                import re
                match = re.search(r'(\d+)', duration_str)
                if match:
                    days = int(match.group(1))
                    total_seconds = days * 86400
                    end_time = datetime.now(timezone.utc) + timedelta(days=days)
            elif 'second' in duration_str or duration_str.endswith('s'):
                # Extract number from string like "30 seconds" or "30s"
                import re
                match = re.search(r'(\d+)', duration_str)
                if match:
                    seconds = int(match.group(1))
                    total_seconds = seconds
                    end_time = datetime.now(timezone.utc) + timedelta(seconds=seconds)
            else:
                # Try direct numeric parsing with default to minutes
                try:
                    minutes = int(duration_str)
                    total_seconds = minutes * 60
                    end_time = datetime.now(timezone.utc) + timedelta(minutes=minutes)
                except:
                    pass

            if not end_time:
                await interaction.response.send_message("Invalid duration format! Use formats like: 10 minutes, 2 hours, 1 day, 30s, 30m, 2h, 1d", ephemeral=True)
                return

            # Check minimum time limit (5 seconds)
            if total_seconds < 5:
                await interaction.response.send_message("Giveaway duration must be at least 5 seconds!", ephemeral=True)
                return

            # Parse number of winners
            try:
                num_winners = int(self.winners.value)
                if num_winners < 1:
                    await interaction.response.send_message("Number of winners must be at least 1!", ephemeral=True)
                    return
            except ValueError:
                await interaction.response.send_message("Invalid number of winners!", ephemeral=True)
                return

            # Create embed - RED COLOR for giveaway embeds
            embed = discord.Embed(
                title=f"{self.prize.value}",
                color=0xFF0000  # RED color matching your screenshots
            )

            # Format fields to exactly match the image with live countdown
            embed.add_field(name="Hosted by:", value=interaction.user.mention, inline=False)
            embed.add_field(name="Entries:", value="0", inline=True)
            embed.add_field(name="Winners:", value=str(num_winners), inline=True)
            embed.add_field(name="Time:", value=f"<t:{int(end_time.timestamp())}:R>", inline=True)

            # Add description if provided
            if self.description.value and self.description.value.strip():
                embed.description = self.description.value.strip()

            # Create Enter Giveaway button view
            view = EnterGiveawayView()

            # Create the giveaway message with embed and button
            await interaction.response.send_message(embed=embed, view=view)

            # Get the message to store in database
            message = await interaction.original_response()

            # Store in database
            await db.create_giveaway(
                guild_id=interaction.guild.id,
                host_id=interaction.user.id,
                prize=self.prize.value,
                message_id=message.id,
                channel_id=interaction.channel.id,
                winners=num_winners,
                end_time=end_time.isoformat()
            )

            # Ping the host with notification
            await interaction.followup.send(f"{interaction.user.mention} Your giveaway has been successfully created!", ephemeral=True)

        except Exception as e:
            print(f"Giveaway creation error: {e}")
            try:
                await interaction.response.send_message("An error occurred while creating the giveaway!", ephemeral=True)
            except:
                await interaction.followup.send("An error occurred while creating the giveaway!", ephemeral=True)

# --- Enter Giveaway Button View ---
class EnterGiveawayView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=None)

    @discord.ui.button(label='🎊 Enter Giveaway', style=discord.ButtonStyle.primary, custom_id='enter_giveaway')
    async def enter_giveaway(self, interaction: discord.Interaction, button: discord.ui.Button):
        try:
            # Get giveaway from database
            giveaway = await db.get_giveaway_by_message(interaction.message.id)
            if not giveaway:
                await interaction.response.send_message("This giveaway is no longer valid.", ephemeral=True)
                return

            # Check if giveaway is still active
            if giveaway['status'] == 'ended':
                embed = discord.Embed(
                    description=f"{EMOJIS['warning']} This giveaway has already ended.",
                    color=0x2F3136
                )
                embed.set_footer(text="Only you can see this • Dismiss message")
                await interaction.response.send_message(embed=embed, ephemeral=True)
                return

            # Check if user already entered
            is_entered = await db.check_giveaway_entry(giveaway['id'], interaction.user.id)

            if is_entered:
                # User already entered - send ephemeral message with Leave Giveaway button
                view = LeaveGiveawayView(giveaway['id'], interaction.user.id)

                embed = discord.Embed(
                    description="You have already entered this giveaway!",
                    color=0x2F3136
                )
                embed.set_footer(text="Only you can see this • Dismiss message")

                await interaction.response.send_message(embed=embed, view=view, ephemeral=True)
            else:
                # Enter user in giveaway
                await db.enter_giveaway(giveaway['id'], interaction.user.id)

                # Update entries count in the embed
                try:
                    # Get updated entries count
                    entries_count = await db.get_giveaway_entries_count(giveaway['id'])

                    # Update the embed
                    embed = interaction.message.embeds[0]
                    for i, field in enumerate(embed.fields):
                        if field.name == "Entries:":
                            embed.set_field_at(i, name="Entries:", value=str(entries_count), inline=True)
                            break

                    await interaction.message.edit(embed=embed, view=self)

                    # Send confirmation
                    await interaction.response.send_message("You have successfully entered the giveaway!", ephemeral=True)

                except Exception as e:
                    print(f"Error updating giveaway entries count: {e}")
                    await interaction.response.send_message("You have entered the giveaway!", ephemeral=True)

        except Exception as e:
            print(f"Error in enter_giveaway button: {e}")
            await interaction.response.send_message("An error occurred while entering the giveaway.", ephemeral=True)

# --- Leave Giveaway Button View ---
class LeaveGiveawayView(discord.ui.View):
    def __init__(self, giveaway_id, user_id):
        super().__init__(timeout=None)
        self.giveaway_id = giveaway_id
        self.user_id = user_id

    @discord.ui.button(label='❌ Leave Giveaway', style=discord.ButtonStyle.danger, custom_id='leave_giveaway')
    async def leave_giveaway(self, interaction: discord.Interaction, button: discord.ui.Button):
        try:
            # Remove user from giveaway
            await db.leave_giveaway(self.giveaway_id, self.user_id)

            # Update entries count in the embed
            try:
                # Get updated entries count
                entries_count = await db.get_giveaway_entries_count(self.giveaway_id)

                # Update the embed in the original message
                embed = interaction.message.embeds[0]
                for i, field in enumerate(embed.fields):
                    if field.name == "Entries:":
                        embed.set_field_at(i, name="Entries:", value=str(entries_count), inline=True)
                        break

                # Find the original message and update it
                giveaway = await db.get_giveaway(self.giveaway_id)
                if giveaway:
                    channel = bot.get_channel(giveaway['channel_id'])
                    if channel:
                        try:
                            message = await channel.fetch_message(giveaway['message_id'])
                            view = EnterGiveawayView()
                            await message.edit(embed=embed, view=view)
                        except:
                            pass  # Message might be deleted

                # Send confirmation
                await interaction.response.send_message("You have left the giveaway!", ephemeral=True)

            except Exception as e:
                print(f"Error updating giveaway entries count after leaving: {e}")
                await interaction.response.send_message("You have left the giveaway!", ephemeral=True)

        except Exception as e:
            print(f"Error in leave_giveaway button: {e}")
            await interaction.response.send_message("An error occurred while leaving the giveaway.", ephemeral=True)

# --- EVENTS ---
@bot.event
async def on_ready():
    print(f'{bot.user} has connected to Discord!')
    await db.create_tables()
    
    # Cache invites for all guilds
    for guild in bot.guilds:
        await cache_invites(guild)
    
    # Start the giveaway task
    giveaway_task.start()
    
    # Sync slash commands
    try:
        synced = await bot.tree.sync()
        print(f"Synced {len(synced)} slash commands")
    except Exception as e:
        print(f"Failed to sync commands: {e}")

@bot.event
async def on_guild_join(guild):
    await cache_invites(guild)

@bot.event
async def on_invite_create(invite):
    guild = invite.guild
    inviter_id = invite.inviter.id if invite.inviter else None
    await db.upsert_invite_code(invite.code, guild.id, inviter_id, invite.uses, invite.max_uses)
    await cache_invites(guild)

@bot.event
async def on_invite_delete(invite):
    await cache_invites(invite.guild)

@bot.event
async def on_member_join(member):
    guild = member.guild
    
    # Create a unique identifier for this join event
    join_key = f"{member.id}_{guild.id}_{int(datetime.now().timestamp())}"
    
    # Check if we've already processed this join (within the last second)
    if join_key in processed_joins:
        return
    
    # Add to processed set and clean up old entries
    processed_joins.add(join_key)
    if len(processed_joins) > 1000:  # Keep only recent joins
        processed_joins.clear()
    
    print(f"Member {member.name} joined {guild.name}")
    
    try:
        # Get new invites
        new_invites = await guild.invites()
        old_invites = invite_cache.get(guild.id, {})
        
        # Find which invite was used
        used_invite = None
        inviter = None
        
        for invite in new_invites:
            old_uses = old_invites.get(invite.code, 0)
            if invite.uses > old_uses:
                used_invite = invite
                inviter = invite.inviter
                break
        
        # Update database
        if used_invite and inviter:
            print(f"Invite {used_invite.code} was used by {inviter.name}")
            
            # Check account age (less than 7 days = fake)
            account_age = datetime.now(timezone.utc) - member.created_at
            if account_age.days < 7:
                await db.add_fake_invite(inviter.id, guild.id, member.id)
                print(f"Added fake invite for {member.name} (account age: {account_age.days} days)")
            else:
                # Check if this user was previously invited and left
                was_previously_invited = await db.check_previous_invite_relationship(guild.id, inviter.id, member.id)
                if was_previously_invited:
                    print(f"User {member.name} was previously invited by {inviter.name} and returned")
                
                await db.add_invite(inviter.id, guild.id, member.id)
                print(f"Added normal invite for {member.name}")
            
            # Update invite code in database
            await db.upsert_invite_code(used_invite.code, guild.id, inviter.id, used_invite.uses, used_invite.max_uses)
        else:
            print(f"Could not determine which invite was used for {member.name}")
        
        # Update cache
        await cache_invites(guild)
        
        # Send welcome message if channel is set
        settings = await db.get_guild_settings(guild.id)
        if settings and settings.get('welcome_channel_id'):
            welcome_channel = bot.get_channel(settings['welcome_channel_id'])
            if welcome_channel:
                # Build description exactly like your screenshots
                description = f"Welcome to **EuropeMc Giveaways | 150T Per Invite**, {member.mention}!"
                
                if used_invite and inviter:
                    user_stats = await db.get_user_invites(inviter.id, guild.id)
                    description += f"\nInvited by: {inviter.mention} | {inviter.display_name}"
                
                # Add fake invite warning for new accounts (< 7 days)
                account_age = datetime.now(timezone.utc) - member.created_at
                if account_age.days < 7:
                    description += f"\n⚠️ Account is new (< {account_age.days} days old) — counted as a fake invite."
                
                # Create embed with red border like your screenshots
                embed = discord.Embed(
                    title="👋 Welcome!",
                    description=description,
                    color=0xFF0000
                )
                embed.add_field(name="", value=f"Member #{guild.member_count}", inline=False)
                embed.set_thumbnail(url=member.display_avatar.url)
                
                try:
                    await welcome_channel.send(embed=embed)
                except Exception as e:
                    print(f"Failed to send welcome message: {e}")
        
        # Send mod log for member join - EXACT format from your screenshots
        mod_log_channel_id = await db.get_mod_log_channel(guild.id)
        if mod_log_channel_id:
            mod_channel = guild.get_channel(mod_log_channel_id)
            if mod_channel:
                account_age = datetime.now(timezone.utc) - member.created_at
                embed = discord.Embed(
                    title="Member Joined",
                    description=f"{member.mention} {member.name}\n\nAccount Age: {account_age.days} days\nID: {member.id} • {datetime.now().strftime('%m/%d/%y, %I:%M %p')}",
                    color=0xFF0000,  # Red color exactly like screenshots
                    timestamp=datetime.now(timezone.utc)
                )
                embed.set_author(name=member.name, icon_url=member.display_avatar.url)
                try:
                    await mod_channel.send(embed=embed)
                except Exception as e:
                    print(f"Failed to send mod log: {e}")
    
    except Exception as e:
        print(f"Error handling member join for {member.name}: {e}")

@bot.event
async def on_member_remove(member):
    guild = member.guild
    
    print(f"Member {member.name} left {guild.name}")
    
    try:
        # Handle member leave in database
        await db.handle_member_leave(guild.id, member.id)
        
        # Send mod log for member leave - EXACT format from your screenshots
        mod_log_channel_id = await db.get_mod_log_channel(guild.id)
        if mod_log_channel_id:
            mod_channel = guild.get_channel(mod_log_channel_id)
            if mod_channel:
                embed = discord.Embed(
                    title="Member Left",
                    description=f"{member.mention} {member.name}\n\nID: {member.id} • {datetime.now().strftime('%m/%d/%y, %I:%M %p')}",
                    color=0xFF0000,  # Red color exactly like screenshots
                    timestamp=datetime.now(timezone.utc)
                )
                embed.set_author(name=member.name, icon_url=member.display_avatar.url)
                try:
                    await mod_channel.send(embed=embed)
                except Exception as e:
                    print(f"Failed to send mod log: {e}")
    
    except Exception as e:
        print(f"Error handling member leave for {member.name}: {e}")

# --- MOD LOG EVENTS ---
@bot.event
async def on_message_edit(before, after):
    """Handle message edits for mod logs - EXACT format from screenshots"""
    try:
        if before.author.bot:
            return
            
        mod_log_channel_id = await db.get_mod_log_channel(before.guild.id)
        if mod_log_channel_id:
            mod_channel = before.guild.get_channel(mod_log_channel_id)
            if mod_channel:
                embed = discord.Embed(
                    title="Message Edited",
                    description=f"{before.author.mention} {before.author.name}\n\n**Before:** {before.content[:1000]}\n**After:** {after.content[:1000]}\n\nID: {before.id} • {datetime.now().strftime('%m/%d/%y, %I:%M %p')}",
                    color=0xFF0000,
                    timestamp=datetime.now(timezone.utc)
                )
                embed.set_author(name=before.author.name, icon_url=before.author.display_avatar.url)
                await mod_channel.send(embed=embed)
    except Exception as e:
        print(f"Error in message edit: {e}")

@bot.event
async def on_message_delete(message):
    """Handle message deletions for mod logs - EXACT format from screenshots"""
    try:
        if message.author.bot:
            return
            
        mod_log_channel_id = await db.get_mod_log_channel(message.guild.id)
        if mod_log_channel_id:
            mod_channel = message.guild.get_channel(mod_log_channel_id)
            if mod_channel:
                embed = discord.Embed(
                    title="Message Deleted",
                    description=f"{message.author.mention} {message.author.name}\n\n**Content:** {message.content[:1000]}\n\nID: {message.id} • {datetime.now().strftime('%m/%d/%y, %I:%M %p')}",
                    color=0xFF0000,
                    timestamp=datetime.now(timezone.utc)
                )
                embed.set_author(name=message.author.name, icon_url=message.author.display_avatar.url)
                await mod_channel.send(embed=embed)
    except Exception as e:
        print(f"Error in message delete: {e}")

@bot.event
async def on_member_ban(guild, user):
    """Handle member bans for mod logs"""
    try:
        mod_log_channel_id = await db.get_mod_log_channel(guild.id)
        if mod_log_channel_id:
            mod_channel = guild.get_channel(mod_log_channel_id)
            if mod_channel:
                embed = discord.Embed(
                    title="Member Banned",
                    description=f"{user.mention} {user.name}\n\nID: {user.id} • {datetime.now().strftime('%m/%d/%y, %I:%M %p')}",
                    color=0xFF0000,
                    timestamp=datetime.now(timezone.utc)
                )
                embed.set_author(name=user.name, icon_url=user.display_avatar.url)
                await mod_channel.send(embed=embed)
    except Exception as e:
        print(f"Error in member ban: {e}")

@bot.event
async def on_member_unban(guild, user):
    """Handle member unbans for mod logs"""
    try:
        mod_log_channel_id = await db.get_mod_log_channel(guild.id)
        if mod_log_channel_id:
            mod_channel = guild.get_channel(mod_log_channel_id)
            if mod_channel:
                embed = discord.Embed(
                    title="Member Unbanned",
                    description=f"{user.mention} {user.name}\n\nID: {user.id} • {datetime.now().strftime('%m/%d/%y, %I:%M %p')}",
                    color=0xFF0000,
                    timestamp=datetime.now(timezone.utc)
                )
                embed.set_author(name=user.name, icon_url=user.display_avatar.url)
                await mod_channel.send(embed=embed)
    except Exception as e:
        print(f"Error in member unban: {e}")

# --- GIVEAWAY TASK ---
@tasks.loop(seconds=10)
async def giveaway_task():
    """Check for giveaways that need to end"""
    try:
        active_giveaways = await db.get_active_giveaways()
        
        for giveaway in active_giveaways:
            end_time = datetime.fromisoformat(giveaway['end_time'])
            
            if datetime.now(timezone.utc) >= end_time:
                # End this giveaway
                await end_giveaway(giveaway)
    
    except Exception as e:
        print(f"Error in giveaway task: {e}")

@giveaway_task.before_loop
async def before_giveaway_task():
    await bot.wait_until_ready()

async def end_giveaway(giveaway):
    """End a giveaway and select winners"""
    try:
        # Get all entries - fix the dictionary issue
        entries = await db.get_giveaway_entries(giveaway['id'])
        
        channel = bot.get_channel(giveaway['channel_id'])
        if not channel:
            return
            
        guild = bot.get_guild(giveaway['guild_id'])
        if not guild:
            return
            
        if not entries:
            # No entries - announce no winner
            embed = discord.Embed(
                title="🎉 Congratulations!",
                description=f"**Prize:** {giveaway['prize']}\n\nNo one entered this giveaway.",
                color=0xFF0000  # RED color for giveaway results
            )
        else:
            # Select winners - fix the random.sample issue
            num_winners = min(giveaway['winners'], len(entries))
            winner_entries = random.sample(entries, num_winners)
            
            winner_mentions = []
            for winner_entry in winner_entries:
                user_id = winner_entry['user_id']  # Extract user_id from dictionary
                user = guild.get_member(user_id)
                if user:
                    winner_mentions.append(user.mention)
            
            # First send winner pings exactly like your image
            if winner_mentions:
                winner_pings = " ".join(winner_mentions)
                await channel.send(f"🎉 {winner_pings}")
            
            # EXACT format from your screenshot
            embed = discord.Embed(
                title="🎉 Congratulations!",
                color=0xFF0000  # RED color matching your screenshot
            )
            
            # Build description exactly like your screenshot
            description = f"**Prize:** {giveaway['prize']}\n"
            if winner_mentions:
                description += f"**Winner(s):** {', '.join(winner_mentions)}\n"
            
            host = guild.get_member(giveaway['host_id'])
            if host:
                description += f"**Hosted by:** {host.mention}\n\n"
            
            description += "─────────────────────────\n\n"
            description += f"• Open a ticket in <#{TICKET_CHANNEL_ID}>\n"
            description += "• Please take a screenshot of this message and send it in your claim ticket!"
            
            embed.description = description

        # Send results message
        await channel.send(embed=embed)

        # Update original giveaway message
        try:
            message = await channel.fetch_message(giveaway['message_id'])
            original_embed = message.embeds[0]
            original_embed.title = f"🎉 {giveaway['prize']} (ENDED)"
            original_embed.color = 0x808080  # Gray for ended
            
            # Update time field to show "Ended"
            for i, field in enumerate(original_embed.fields):
                if field.name == "Time:":
                    original_embed.set_field_at(i, name="Time:", value="Ended", inline=True)
                    break
            
            # Remove the button
            await message.edit(embed=original_embed, view=None)
        except Exception as e:
            print(f"Error updating original giveaway message: {e}")
        
        # Mark giveaway as ended
        await db.end_giveaway(giveaway['id'])
        
    except Exception as e:
        print(f"Error ending giveaway {giveaway['id']}: {e}")

# --- SLASH COMMANDS ---

@bot.tree.command(name="ping", description="Send a giveaway ping")
@app_commands.describe(giveaway_role="Role to ping for giveaway", person="Person hosting the giveaway")
async def ping(interaction: discord.Interaction, giveaway_role: discord.Role = None, person: discord.Member = None):
    if not await check_command_permission(interaction, 'ping'):
        await interaction.response.send_message("You don't have permission to use this command.", ephemeral=True)
        return
    
    # Build ping message exactly like your screenshot
    ping_text = ""
    if giveaway_role:
        ping_text = f"{giveaway_role.mention} "
    
    # The main message format from your screenshot - properly mention the person
    host_mention = person.mention if person else interaction.user.mention
    message = f"{ping_text}Make sure to join! W {host_mention} for hosting a giveaway! 🎉"
    
    await interaction.response.send_message(message)

@bot.tree.command(name="invites", description="Check invite count for a user")
@app_commands.describe(user="User to check invites for (leave empty for yourself)")
async def invites(interaction: discord.Interaction, user: discord.Member = None):
    if not await check_command_permission(interaction, 'invites'):
        await interaction.response.send_message("You don't have permission to use this command.", ephemeral=True)
        return
    
    target_user = user or interaction.user
    stats = await db.get_user_invites(target_user.id, interaction.guild.id)
    
    embed = discord.Embed(
        title=f"Invite Stats for {target_user.display_name}",
        description=f"Joined: {stats['total']}\nLeft: {stats['left']}\nFake Invites (accounts < 7 days): {stats['fake']}\nNet Invites: {stats['net']}",
        color=0xFF0000
    )
    embed.set_thumbnail(url=target_user.display_avatar.url)
    
    await interaction.response.send_message(embed=embed)

@bot.tree.command(name="leaderboard", description="Show top inviters")
@app_commands.describe(limit="Number of users to show (default: 10)")
async def leaderboard(interaction: discord.Interaction, limit: int = 10):
    if not await check_command_permission(interaction, 'leaderboard'):
        await interaction.response.send_message("You don't have permission to use this command.", ephemeral=True)
        return
    
    if limit < 1 or limit > 25:
        await interaction.response.send_message("Limit must be between 1 and 25.", ephemeral=True)
        return
    
    leaderboard = await db.get_invite_leaderboard(interaction.guild.id, limit)
    
    if not leaderboard:
        embed = discord.Embed(
            title=f"{EMOJIS['trophy']} Invite Leaderboard",
            description="No invite data found.",
            color=COLORS['yellow']
        )
        await interaction.response.send_message(embed=embed)
        return
    
    embed = discord.Embed(
        title=f"🏆 Invite Leaderboard",
        color=0xFFD700  # Gold color like your screenshot
    )
    
    description = ""
    for i, data in enumerate(leaderboard, 1):
        user = interaction.guild.get_member(data['user_id'])
        username = user.mention if user else f"<@{data['user_id']}>"
        
        description += f"**{i}.** {username} → **{data['net']}** (joined: {data['total']}, left: {data['left']})\n"
    
    embed.description = description
    await interaction.response.send_message(embed=embed)

@bot.tree.command(name="addclaims", description="Add claims to a user")
@app_commands.describe(user="User to add claims to", amount="Number of claims to add")
async def addclaims(interaction: discord.Interaction, user: discord.Member, amount: int):
    if not await check_command_permission(interaction, 'addclaims'):
        await interaction.response.send_message("You don't have permission to use this command.", ephemeral=True)
        return
    
    if amount <= 0:
        await interaction.response.send_message("Amount must be positive.", ephemeral=True)
        return
    
    await db.add_claims(user.id, interaction.guild.id, amount)
    
    embed = discord.Embed(
        title=f"{EMOJIS['check']} Claims Added",
        description=f"Added {amount} claims to {user.mention}",
        color=COLORS['green']
    )
    await interaction.response.send_message(embed=embed)

@bot.tree.command(name="removeclaims", description="Remove claims from a user")
@app_commands.describe(user="User to remove claims from", amount="Number of claims to remove")
async def removeclaims(interaction: discord.Interaction, user: discord.Member, amount: int):
    if not await check_command_permission(interaction, 'removeclaims'):
        await interaction.response.send_message("You don't have permission to use this command.", ephemeral=True)
        return
    
    if amount <= 0:
        await interaction.response.send_message("Amount must be positive.", ephemeral=True)
        return
    
    await db.remove_claims(user.id, interaction.guild.id, amount)
    
    embed = discord.Embed(
        title=f"{EMOJIS['check']} Claims Removed",
        description=f"Removed {amount} claims from {user.mention}",
        color=COLORS['orange']
    )
    await interaction.response.send_message(embed=embed)

@bot.tree.command(name="claimcheck", description="Check a user's claim count")
@app_commands.describe(user="User to check claims for (leave empty for yourself)")
async def claimcheck(interaction: discord.Interaction, user: discord.Member = None):
    if not await check_command_permission(interaction, 'claimcheck'):
        await interaction.response.send_message("You don't have permission to use this command.", ephemeral=True)
        return
    
    target_user = user or interaction.user
    stats = await db.get_user_invites(target_user.id, interaction.guild.id)
    
    embed = discord.Embed(
        title=f"{EMOJIS['chart']} Claim Check",
        description=f"{target_user.mention} has claimed {stats['claimed']} invites.",
        color=0x5865F2
    )
    
    await interaction.response.send_message(embed=embed)

@bot.tree.command(name="syncinvites", description="Sync historical invite data")
async def syncinvites(interaction: discord.Interaction):
    if not await check_command_permission(interaction, 'syncinvites'):
        await interaction.response.send_message("You don't have permission to use this command.", ephemeral=True)
        return
    
    await interaction.response.defer()
    
    try:
        invites = await interaction.guild.invites()
        invite_data = {}
        
        for invite in invites:
            if invite.inviter:
                invite_data[invite.code] = {
                    'inviter_id': invite.inviter.id,
                    'uses': invite.uses
                }
        
        synced_count = await db.sync_historical_invites(interaction.guild.id, invite_data)
        
        embed = discord.Embed(
            title=f"{EMOJIS['check']} Invite Sync Complete",
            description=f"Successfully synced {synced_count} invite records with historical data.",
            color=COLORS['green']
        )
        await interaction.followup.send(embed=embed)
    
    except Exception as e:
        print(f"Error syncing invites: {e}")
        embed = discord.Embed(
            title=f"{EMOJIS['cross']} Sync Failed",
            description="An error occurred while syncing invite data.",
            color=COLORS['red']
        )
        await interaction.followup.send(embed=embed)

# --- GIVEAWAY COMMANDS ---

@bot.tree.command(name="gcreate", description="Create a new giveaway")
async def gcreate(interaction: discord.Interaction):
    if not await check_command_permission(interaction, 'gcreate'):
        await interaction.response.send_message("You don't have permission to use this command.", ephemeral=True)
        return
    
    modal = GiveawayModal()
    await interaction.response.send_modal(modal)

@bot.tree.command(name="glist", description="List active giveaways")
async def glist(interaction: discord.Interaction):
    if not await check_command_permission(interaction, 'glist'):
        await interaction.response.send_message("You don't have permission to use this command.", ephemeral=True)
        return
    
    giveaways = await db.get_guild_giveaways(interaction.guild.id)
    
    if not giveaways:
        embed = discord.Embed(
            title=f"{EMOJIS['gift']} Active Giveaways",
            description="No active giveaways found.",
            color=COLORS['blue']
        )
        await interaction.response.send_message(embed=embed)
        return
    
    embed = discord.Embed(
        title=f"{EMOJIS['gift']} Active Giveaways",
        color=COLORS['blue']
    )
    
    for giveaway in giveaways:
        host = interaction.guild.get_member(giveaway['host_id'])
        host_name = host.display_name if host else "Unknown"
        
        end_time = datetime.fromisoformat(giveaway['end_time'])
        timestamp = int(end_time.timestamp())
        
        embed.add_field(
            name=giveaway['prize'],
            value=f"Host: {host_name}\nEnds: <t:{timestamp}:R>\nWinners: {giveaway['winners']}",
            inline=True
        )
    
    await interaction.response.send_message(embed=embed)

@bot.tree.command(name="gend", description="Force end a giveaway")
@app_commands.describe(message_id="Message ID of the giveaway to end")
async def gend(interaction: discord.Interaction, message_id: str):
    if not await check_command_permission(interaction, 'gend'):
        await interaction.response.send_message("You don't have permission to use this command.", ephemeral=True)
        return
    
    try:
        msg_id = int(message_id)
    except ValueError:
        await interaction.response.send_message("Invalid message ID.", ephemeral=True)
        return
    
    giveaway = await db.get_giveaway_by_message(msg_id)
    
    if not giveaway:
        await interaction.response.send_message("Giveaway not found.", ephemeral=True)
        return
    
    if giveaway['status'] == 'ended':
        await interaction.response.send_message("This giveaway has already ended.", ephemeral=True)
        return
    
    await end_giveaway(giveaway)
    
    embed = discord.Embed(
        title=f"{EMOJIS['check']} Giveaway Ended",
        description=f"Successfully ended the giveaway: **{giveaway['prize']}**",
        color=COLORS['green']
    )
    await interaction.response.send_message(embed=embed)

@bot.tree.command(name="greroll", description="Reroll a giveaway winner")
@app_commands.describe(message_id="Message ID of the giveaway to reroll")
async def greroll(interaction: discord.Interaction, message_id: str):
    if not await check_command_permission(interaction, 'greroll'):
        await interaction.response.send_message("You don't have permission to use this command.", ephemeral=True)
        return
    
    try:
        msg_id = int(message_id)
    except ValueError:
        await interaction.response.send_message("Invalid message ID.", ephemeral=True)
        return
    
    giveaway = await db.get_giveaway_by_message(msg_id)
    
    if not giveaway:
        await interaction.response.send_message("Giveaway not found.", ephemeral=True)
        return
    
    if giveaway['status'] != 'ended':
        await interaction.response.send_message("This giveaway hasn't ended yet.", ephemeral=True)
        return
    
    # Get all entries
    entries = await db.get_giveaway_entries(giveaway['id'])
    
    if not entries:
        await interaction.response.send_message("No entries found for this giveaway.", ephemeral=True)
        return
    
    # Select new winner(s)
    num_winners = min(giveaway['winners'], len(entries))
    winner_entries = random.sample(entries, num_winners)
    
    channel = bot.get_channel(giveaway['channel_id'])
    if channel:
        winner_mentions = []
        for winner_entry in winner_entries:
            user_id = winner_entry['user_id']
            user = interaction.guild.get_member(user_id)
            if user:
                winner_mentions.append(user.mention)
        
        # First send winner pings
        if winner_mentions:
            winner_pings = " ".join(winner_mentions)
            await channel.send(f"🎉 {winner_pings}")
        
        # EXACT format from your screenshot for reroll
        embed = discord.Embed(
            title="🎉 Congratulations!",
            color=0xFF0000  # RED color matching your screenshot
        )
        
        # Build description exactly like your screenshot
        description = f"**Prize:** {giveaway['prize']}\n"
        if winner_mentions:
            description += f"**Winner(s):** {', '.join(winner_mentions)}\n"
        
        host = interaction.guild.get_member(giveaway['host_id'])
        if host:
            description += f"**Hosted by:** {host.mention}\n\n"
        
        description += "─────────────────────────\n\n"
        description += f"• Open a ticket in <#{TICKET_CHANNEL_ID}>\n"
        description += "• Please take a screenshot of this message and send it in your claim ticket!"
        
        embed.description = description
        
        await channel.send(embed=embed)
    
    embed = discord.Embed(
        title=f"{EMOJIS['check']} Giveaway Rerolled",
        description=f"Successfully rerolled the giveaway: **{giveaway['prize']}**",
        color=COLORS['green']
    )
    await interaction.response.send_message(embed=embed)

# --- ADMIN COMMANDS ---

@bot.tree.command(name="setwelcome", description="Set welcome channel")
@app_commands.describe(channel="Channel to send welcome messages")
async def setwelcome(interaction: discord.Interaction, channel: discord.TextChannel):
    if not await check_command_permission(interaction, 'setwelcome'):
        await interaction.response.send_message("You don't have permission to use this command.", ephemeral=True)
        return
    
    await db.set_welcome_channel(interaction.guild.id, channel.id)
    
    embed = discord.Embed(
        title=f"{EMOJIS['check']} Welcome Channel Set",
        description=f"Welcome messages will now be sent to {channel.mention}",
        color=COLORS['green']
    )
    await interaction.response.send_message(embed=embed)

@bot.tree.command(name="setstafflog", description="Set staff log channel")
@app_commands.describe(channel="Channel to send staff logs")
async def setstafflog(interaction: discord.Interaction, channel: discord.TextChannel):
    if not await check_command_permission(interaction, 'setstafflog'):
        await interaction.response.send_message("You don't have permission to use this command.", ephemeral=True)
        return
    
    await db.set_staff_log_channel(interaction.guild.id, channel.id)
    
    embed = discord.Embed(
        title=f"{EMOJIS['check']} Staff Log Channel Set",
        description=f"Staff logs will now be sent to {channel.mention}",
        color=COLORS['green']
    )
    await interaction.response.send_message(embed=embed)

@bot.tree.command(name="setmodlogs", description="Set mod log channel")
@app_commands.describe(channel="Channel to send mod logs")
async def setmodlogs(interaction: discord.Interaction, channel: discord.TextChannel):
    if not await check_command_permission(interaction, 'setmodlogs'):
        await interaction.response.send_message("You don't have permission to use this command.", ephemeral=True)
        return
    
    await db.set_mod_log_channel(interaction.guild.id, channel.id)
    
    embed = discord.Embed(
        title=f"{EMOJIS['check']} Mod Log Channel Set",
        description=f"Mod logs will now be sent to {channel.mention}",
        color=COLORS['green']
    )
    await interaction.response.send_message(embed=embed)

@bot.tree.command(name="testwelcome", description="Test welcome message")
async def testwelcome(interaction: discord.Interaction):
    if not await check_command_permission(interaction, 'testwelcome'):
        await interaction.response.send_message("You don't have permission to use this command.", ephemeral=True)
        return
    
    settings = await db.get_guild_settings(interaction.guild.id)
    if not settings or not settings.get('welcome_channel_id'):
        await interaction.response.send_message("Welcome channel not set. Use `/setwelcome` first.", ephemeral=True)
        return
    
    welcome_channel = bot.get_channel(settings['welcome_channel_id'])
    if not welcome_channel:
        await interaction.response.send_message("Welcome channel not found.", ephemeral=True)
        return
    
    member = interaction.user
    guild = interaction.guild
    
    # Create test welcome embed - EXACT format from your screenshots
    description = f"Welcome to **EuropeMc Giveaways | 150T Per Invite**, {member.mention}!"
    description += f"\nInvited by: Test User (This is a test)"
    
    embed = discord.Embed(
        title="👋 Welcome!",
        description=description,
        color=0xFF0000  # Red color exactly like your screenshots
    )
    embed.add_field(name="", value=f"Member #{guild.member_count}", inline=False)
    embed.set_thumbnail(url=member.display_avatar.url)
    
    try:
        await welcome_channel.send(embed=embed)
        await interaction.response.send_message(f"Test welcome message sent to {welcome_channel.mention}!", ephemeral=True)
    except Exception as e:
        await interaction.response.send_message(f"Failed to send test message: {str(e)}", ephemeral=True)

# --- PERMISSION COMMANDS ---

@bot.tree.command(name="addcmdperm", description="Add command permission to a role")
@app_commands.describe(role="Role to grant permission", command="Command name")
@app_commands.choices(command=[app_commands.Choice(name=cmd, value=cmd) for cmd in AVAILABLE_COMMANDS])
async def addcmdperm(interaction: discord.Interaction, role: discord.Role, command: str):
    if not await check_command_permission(interaction, 'addcmdperm'):
        await interaction.response.send_message("You don't have permission to use this command.", ephemeral=True)
        return
    
    try:
        await db.add_role_permission(interaction.guild.id, role.id, command)
        
        embed = discord.Embed(
            title=f"{EMOJIS['check']} Permission Added",
            description=f"Role {role.mention} can now use `/{command}`",
            color=COLORS['green']
        )
        await interaction.response.send_message(embed=embed)
    
    except Exception as e:
        if "UNIQUE constraint failed" in str(e):
            await interaction.response.send_message(f"Role {role.mention} already has permission for `/{command}`", ephemeral=True)
        else:
            await interaction.response.send_message("An error occurred while adding permission.", ephemeral=True)

@bot.tree.command(name="removecmdperm", description="Remove command permission from a role")
@app_commands.describe(role="Role to remove permission from", command="Command name")
@app_commands.choices(command=[app_commands.Choice(name=cmd, value=cmd) for cmd in AVAILABLE_COMMANDS])
async def removecmdperm(interaction: discord.Interaction, role: discord.Role, command: str):
    if not await check_command_permission(interaction, 'removecmdperm'):
        await interaction.response.send_message("You don't have permission to use this command.", ephemeral=True)
        return
    
    success = await db.remove_role_permission(interaction.guild.id, role.id, command)
    
    if success:
        embed = discord.Embed(
            title=f"{EMOJIS['check']} Permission Removed",
            description=f"Role {role.mention} can no longer use `/{command}`",
            color=COLORS['orange']
        )
        await interaction.response.send_message(embed=embed)
    else:
        await interaction.response.send_message(f"Role {role.mention} doesn't have permission for `/{command}`", ephemeral=True)

@bot.tree.command(name="listcmdperm", description="List all command permissions")
async def listcmdperm(interaction: discord.Interaction):
    if not await check_command_permission(interaction, 'listcmdperm'):
        await interaction.response.send_message("You don't have permission to use this command.", ephemeral=True)
        return
    
    permissions = await db.get_all_role_permissions(interaction.guild.id)
    
    if not permissions:
        embed = discord.Embed(
            title=f"{EMOJIS['chart']} Command Permissions",
            description="No custom permissions set. All commands use default Discord permissions.",
            color=COLORS['blue']
        )
        await interaction.response.send_message(embed=embed)
        return
    
    # Group permissions by command
    cmd_perms = {}
    for perm in permissions:
        cmd = perm['command_name']
        if cmd not in cmd_perms:
            cmd_perms[cmd] = []
        
        role = interaction.guild.get_role(perm['role_id'])
        if role:
            cmd_perms[cmd].append(role.mention)
    
    embed = discord.Embed(
        title=f"{EMOJIS['chart']} Command Permissions",
        color=COLORS['blue']
    )
    
    for cmd, roles in cmd_perms.items():
        embed.add_field(
            name=f"/{cmd}",
            value=", ".join(roles),
            inline=False
        )
    
    await interaction.response.send_message(embed=embed)

# --- MODERATION COMMANDS ---

@bot.tree.command(name="promote", description="Promote a user to a role")
@app_commands.describe(user="User to promote", role="Role to promote user to")
async def promote(interaction: discord.Interaction, user: discord.Member, role: discord.Role):
    if not await check_command_permission(interaction, 'promote'):
        await interaction.response.send_message("You don't have permission to use this command!", ephemeral=True)
        return

    try:
        # Add role to user
        await user.add_roles(role)

        # Simple confirmation message
        embed = discord.Embed(
            title="⬆️ User Promoted",
            description=f"{user.mention} has been promoted to {role.mention}",
            color=0x00FF00
        )
        await interaction.response.send_message(embed=embed)

        # Log to staff channel - EXACT format from your image
        try:
            staff_channel_id = await db.get_staff_log_channel(interaction.guild.id)
            if staff_channel_id:
                staff_channel = interaction.guild.get_channel(staff_channel_id)
                if staff_channel:
                    # Create embed exactly like your image
                    log_embed = discord.Embed(
                        title="⬆️ Staff Promotion ⬆️",
                        description=f"<@{user.id}> Has Been **PROMOTED** to {role.mention}\n\nPromoted By: <@{interaction.user.id}>",
                        color=0x00FF7F,  # Green color matching your screenshot
                        timestamp=datetime.now(timezone.utc)
                    )
                    log_embed.set_thumbnail(url=user.display_avatar.url)
                    log_embed.set_footer(
                        text=f"Updated by {interaction.user.display_name} • {datetime.now().strftime('%m/%d/%y, %I:%M %p')}",
                        icon_url=interaction.user.display_avatar.url
                    )

                    await staff_channel.send(embed=log_embed)
        except Exception as e:
            print(f"Staff log error in promote: {e}")

    except Exception as e:
        print(f"Promote error: {e}")
        if not interaction.response.is_done():
            await interaction.response.send_message("An error occurred during promotion.", ephemeral=True)
        else:
            await interaction.followup.send("An error occurred during promotion.", ephemeral=True)

@bot.tree.command(name="demote", description="Demote a user to a role")
@app_commands.describe(user="User to demote", role="Role to demote user to", reason="Reason for demotion")
async def demote(interaction: discord.Interaction, user: discord.Member, role: discord.Role, reason: str = "No reason provided"):
    if not await check_command_permission(interaction, 'demote'):
        await interaction.response.send_message("You don't have permission to use this command!", ephemeral=True)
        return

    try:
        # Get user's current roles
        user_roles = [r for r in user.roles if not r.is_default()]
        
        # Remove all roles above the target role
        roles_to_remove = []
        target_role_position = role.position
        
        for user_role in user_roles:
            if user_role.position > target_role_position:
                roles_to_remove.append(user_role)
        
        # Remove higher roles and ensure they have the target role
        if roles_to_remove:
            await user.remove_roles(*roles_to_remove)
        
        if role not in user.roles:
            await user.add_roles(role)

        # Simple confirmation embed
        embed = discord.Embed(
            title="⬇️ User Demoted",
            description=f"{user.mention} has been demoted to {role.mention}",
            color=0xFF0000
        )
        await interaction.response.send_message(embed=embed)

        # Log to staff channel - EXACT format from your image
        try:
            staff_channel_id = await db.get_staff_log_channel(interaction.guild.id)
            if staff_channel_id:
                staff_channel = interaction.guild.get_channel(staff_channel_id)
                if staff_channel:
                    # Create embed exactly like your image
                    log_embed = discord.Embed(
                        title="⬇️ Staff Demotion ⬇️", 
                        description=f"<@{user.id}> Has Been **DEMOTED** to {role.mention}\n\nDemoted By: <@{interaction.user.id}>",
                        color=0xFF0000,  # Red color matching your screenshot
                        timestamp=datetime.now(timezone.utc)
                    )
                    log_embed.set_thumbnail(url=user.display_avatar.url)
                    log_embed.set_footer(
                        text=f"Updated by {interaction.user.display_name} • {datetime.now().strftime('%m/%d/%y, %I:%M %p')}",
                        icon_url=interaction.user.display_avatar.url
                    )

                    await staff_channel.send(embed=log_embed)
        except Exception as e:
            print(f"Staff log error in demote: {e}")

    except Exception as e:
        print(f"Demote error: {e}")
        if not interaction.response.is_done():
            await interaction.response.send_message("An error occurred during demotion.", ephemeral=True)
        else:
            await interaction.followup.send("An error occurred during demotion.", ephemeral=True)

# Run the bot
if __name__ == "__main__":
    try:
        bot.run(DISCORD_TOKEN)
    except Exception as e:
        print(f"Failed to run bot: {e}")
