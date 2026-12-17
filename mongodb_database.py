# mongodb_database.py - MongoDB operations
import logging
from pymongo import MongoClient
from datetime import datetime
import os

logger = logging.getLogger(__name__)

class MongoDBDatabase:
    def __init__(self):
        self.init_database()
    
    def init_database(self):
        """Initialize MongoDB connection"""
        try:
            # MongoDB connection URL from environment variable
            mongodb_url = os.getenv('MONGODB_URL', '')
            self.client = MongoClient(mongodb_url)
            self.db = self.client['channel_bot_db']
            
            # Create collections
            self.channels = self.db['channels']
            self.member_counts = self.db['member_counts']
            self.broadcasts = self.db['broadcasts']
            self.latest_channel_posts = self.db['latest_channel_posts']
            
            # Create indexes
            self.channels.create_index('channel_id', unique=True)
            self.member_counts.create_index([('channel_id', 1), ('record_date', -1)])
            self.broadcasts.create_index('broadcast_id', unique=True)
            self.latest_channel_posts.create_index('channel_id', unique=True)
            
            logger.info("✅ MongoDB initialized successfully")
        except Exception as e:
            logger.error(f"❌ MongoDB connection error: {e}")
            raise
    
    def register_channel(self, channel_id, channel_name=None, channel_username=None):
        """Register channel in database"""
        try:
            # Check if channel already exists
            existing_channel = self.channels.find_one({'channel_id': str(channel_id)})
            
            if existing_channel:
                # Update activity for existing channel
                self.channels.update_one(
                    {'channel_id': str(channel_id)},
                    {
                        '$set': {
                            'last_activity': datetime.now(),
                            'is_active': True
                        }
                    }
                )
                logger.info(f"📊 Channel activity updated: {channel_id}")
                return False, "Channel already registered. Activity updated!"
            else:
                # Register new channel
                channel_data = {
                    'channel_id': str(channel_id),
                    'channel_name': channel_name,
                    'channel_username': channel_username,
                    'registered_date': datetime.now(),
                    'is_active': True,
                    'forward_count': 0,
                    'last_activity': datetime.now(),
                    'current_members': 0
                }
                self.channels.insert_one(channel_data)
                logger.info(f"✅ New channel registered: {channel_id} - {channel_name}")
                return True, "✅ Channel registered successfully!"
                
        except Exception as e:
            logger.error(f"❌ Registration error: {e}")
            return False, f"❌ Registration failed: {str(e)}"
    
    def increment_forward_count(self, channel_id):
        """Increment forward message count"""
        try:
            self.channels.update_one(
                {'channel_id': str(channel_id)},
                {
                    '$inc': {'forward_count': 1},
                    '$set': {'last_activity': datetime.now()}
                }
            )
        except Exception as e:
            logger.error(f"❌ Forward count error: {e}")
    
    def get_registered_channels(self):
        """Get all registered channels"""
        try:
            channels = list(self.channels.find(
                {'is_active': True}
            ).sort('registered_date', -1))
            
            # Convert MongoDB documents to tuple format for compatibility
            result = []
            for channel in channels:
                result.append((
                    channel['channel_id'],
                    channel.get('channel_name', ''),
                    channel.get('channel_username', ''),
                    channel.get('registered_date', datetime.now()),
                    channel.get('forward_count', 0),
                    channel.get('last_activity', datetime.now()),
                    channel.get('current_members', 0)  # Added current members
                ))
            return result
        except Exception as e:
            logger.error(f"❌ Get channels error: {e}")
            return []

    def save_broadcast(self, broadcast_id, messages, source_chat_id, source_message_id):
        """Persist a broadcast and the channel message IDs needed to delete it."""
        try:
            self.broadcasts.update_one(
                {'broadcast_id': broadcast_id},
                {
                    '$set': {
                        'broadcast_id': broadcast_id,
                        'messages': messages,
                        'source_chat_id': str(source_chat_id),
                        'source_message_id': source_message_id,
                        'created_at': datetime.now()
                    }
                },
                upsert=True
            )
        except Exception as e:
            logger.error(f"❌ Save broadcast error: {e}")
            raise

    def begin_broadcast(self, broadcast_id, source_chat_id, source_message_id):
        """Create a durable broadcast record before sending to any channels."""
        try:
            self.broadcasts.update_one(
                {'broadcast_id': broadcast_id},
                {
                    '$setOnInsert': {
                        'broadcast_id': broadcast_id,
                        'messages': [],
                        'source_chat_id': str(source_chat_id),
                        'source_message_id': source_message_id,
                        'created_at': datetime.now()
                    },
                    '$set': {
                        'status': 'in_progress',
                        'updated_at': datetime.now()
                    }
                },
                upsert=True
            )
        except Exception as e:
            logger.error(f"❌ Begin broadcast error: {e}")
            raise

    def add_broadcast_message(self, broadcast_id, channel_id, message_id, channel_name):
        """Persist each sent message immediately so a restart cannot lose its ID."""
        try:
            result = self.broadcasts.update_one(
                {'broadcast_id': broadcast_id},
                {
                    '$addToSet': {
                        'messages': {
                            'channel_id': str(channel_id),
                            'message_id': message_id,
                            'name': channel_name
                        }
                    },
                    '$set': {'updated_at': datetime.now()}
                }
            )
            if result.matched_count == 0:
                raise ValueError(f"Broadcast not found while saving message: {broadcast_id}")
        except Exception as e:
            logger.error(f"❌ Save broadcast message error: {e}")
            raise

    def complete_broadcast(self, broadcast_id):
        """Mark a broadcast as complete after all channel sends have finished."""
        try:
            result = self.broadcasts.update_one(
                {'broadcast_id': broadcast_id},
                {'$set': {'status': 'completed', 'updated_at': datetime.now()}}
            )
            if result.matched_count == 0:
                raise ValueError(f"Broadcast not found while completing: {broadcast_id}")
        except Exception as e:
            logger.error(f"❌ Complete broadcast error: {e}")
            raise

    def get_broadcast(self, broadcast_id):
        """Get a persisted broadcast by ID."""
        try:
            return self.broadcasts.find_one({'broadcast_id': broadcast_id})
        except Exception as e:
            logger.error(f"❌ Get broadcast error: {e}")
            raise

    def get_broadcast_by_source(self, chat_id, message_id):
        """Find the latest broadcast created from a replied-to source message."""
        try:
            return self.broadcasts.find_one(
                {
                    'source_chat_id': str(chat_id),
                    'source_message_id': message_id
                },
                sort=[('created_at', -1)]
            )
        except Exception as e:
            logger.error(f"❌ Find broadcast by source error: {e}")
            raise

    def remove_broadcast_message(self, broadcast_id, channel_id, message_id):
        """Remove a message from a broadcast after Telegram confirms its deletion."""
        try:
            result = self.broadcasts.update_one(
                {'broadcast_id': broadcast_id},
                {
                    '$pull': {
                        'messages': {
                            'channel_id': str(channel_id),
                            'message_id': message_id
                        }
                    }
                }
            )
            if result.matched_count == 0:
                raise ValueError(f"Broadcast not found while updating: {broadcast_id}")
        except Exception as e:
            logger.error(f"❌ Update broadcast messages error: {e}")
            raise

    def delete_broadcast(self, broadcast_id):
        """Delete a broadcast record after all its messages have been deleted."""
        try:
            result = self.broadcasts.delete_one({'broadcast_id': broadcast_id})
            return result.deleted_count > 0
        except Exception as e:
            logger.error(f"❌ Delete broadcast record error: {e}")
            raise

    def record_latest_channel_post(self, channel_id, message_id, channel_name=None):
        """Store the highest observed post ID for a channel."""
        try:
            self.latest_channel_posts.update_one(
                {'channel_id': str(channel_id)},
                {
                    '$max': {'message_id': int(message_id)},
                    '$set': {
                        'channel_name': channel_name,
                        'updated_at': datetime.now()
                    },
                    '$setOnInsert': {'channel_id': str(channel_id)}
                },
                upsert=True
            )
        except Exception as e:
            logger.error(f"❌ Record latest channel post error: {e}")
            raise

    def get_latest_channel_post(self, channel_id):
        """Get the latest observed post ID for a channel."""
        try:
            return self.latest_channel_posts.find_one({'channel_id': str(channel_id)})
        except Exception as e:
            logger.error(f"❌ Get latest channel post error: {e}")
            raise

    def clear_latest_channel_post(self, channel_id, message_id):
        """Clear a tracked post only if it is still the latest recorded post."""
        try:
            result = self.latest_channel_posts.delete_one({
                'channel_id': str(channel_id),
                'message_id': int(message_id)
            })
            return result.deleted_count > 0
        except Exception as e:
            logger.error(f"❌ Clear latest channel post error: {e}")
            raise
    
    def get_all_channels(self):
        """Get all registered channels with full details"""
        try:
            channels = list(self.channels.find({}).sort('registered_date', -1))
            
            # Convert to list of dictionaries with all fields
            result = []
            for channel in channels:
                result.append({
                    'channel_id': channel['channel_id'],
                    'channel_name': channel.get('channel_name', 'Unknown Channel'),
                    'channel_username': channel.get('channel_username', ''),
                    'registered_date': channel.get('registered_date', datetime.now()),
                    'forward_count': channel.get('forward_count', 0),
                    'last_activity': channel.get('last_activity', datetime.now()),
                    'current_members': channel.get('current_members', 0),
                    'is_active': channel.get('is_active', True)
                })
            return result
        except Exception as e:
            logger.error(f"❌ Get all channels error: {e}")
            return []
    
    def remove_channel(self, channel_id):
        """Remove a channel from database"""
        try:
            result = self.channels.delete_one({'channel_id': str(channel_id)})
            
            if result.deleted_count > 0:
                logger.info(f"✅ Channel removed from database: {channel_id}")
                return True
            else:
                logger.warning(f"⚠️ Channel not found for removal: {channel_id}")
                return False
                
        except Exception as e:
            logger.error(f"❌ Remove channel error: {e}")
            return False
    
    def deactivate_channel(self, channel_id):
        """Deactivate a channel instead of removing it (alternative approach)"""
        try:
            result = self.channels.update_one(
                {'channel_id': str(channel_id)},
                {
                    '$set': {
                        'is_active': False,
                        'deactivated_date': datetime.now()
                    }
                }
            )
            
            if result.modified_count > 0:
                logger.info(f"✅ Channel deactivated: {channel_id}")
                return True
            else:
                logger.warning(f"⚠️ Channel not found for deactivation: {channel_id}")
                return False
                
        except Exception as e:
            logger.error(f"❌ Deactivate channel error: {e}")
            return False
    
    def update_channel_member_count(self, channel_id, member_count):
        """Update channel member count and record in history"""
        try:
            # Update current member count in channels collection
            self.channels.update_one(
                {'channel_id': str(channel_id)},
                {
                    '$set': {
                        'current_members': member_count,
                        'last_activity': datetime.now()
                    }
                }
            )
            
            # Record in member_counts collection for history
            member_count_record = {
                'channel_id': str(channel_id),
                'member_count': member_count,
                'record_date': datetime.now()
            }
            self.member_counts.insert_one(member_count_record)
            
            logger.info(f"Member count updated for channel: {channel_id} - {member_count}")
        except Exception as e:
            logger.error(f"Member count update error: {e}")
    
    def get_today_growth(self, channel_id):
        """Calculate today's member growth"""
        try:
            today_start = datetime.now().replace(hour=0, minute=0, second=0, microsecond=0)
            yesterday_start = today_start.replace(day=today_start.day-1)
            
            # Get today's latest count
            today_record = self.member_counts.find_one(
                {
                    'channel_id': str(channel_id),
                    'record_date': {'$gte': today_start}
                },
                sort=[('record_date', -1)]
            )
            
            # Get yesterday's latest count
            yesterday_record = self.member_counts.find_one(
                {
                    'channel_id': str(channel_id),
                    'record_date': {'$gte': yesterday_start, '$lt': today_start}
                },
                sort=[('record_date', -1)]
            )
            
            if today_record and yesterday_record:
                growth = today_record['member_count'] - yesterday_record['member_count']
                return f"+{growth}" if growth > 0 else str(growth)
            elif today_record:
                return "New tracking"
            else:
                return "No data"
                
        except Exception as e:
            logger.error(f"Growth calculation error: {e}")
            return "Error"
    
    def get_channel_stats(self):
        """Get overall channel statistics"""
        try:
            total_channels = self.channels.count_documents({'is_active': True})
            total_members = self.channels.aggregate([
                {'$match': {'is_active': True}},
                {'$group': {'_id': None, 'total_members': {'$sum': '$current_members'}}}
            ])
            
            total_members_result = list(total_members)
            total_members_count = total_members_result[0]['total_members'] if total_members_result else 0
            
            return {
                'total_channels': total_channels,
                'total_members': total_members_count
            }
        except Exception as e:
            logger.error(f"Channel stats error: {e}")
            return {'total_channels': 0, 'total_members': 0}
    
    def cleanup_inactive_channels(self, days_inactive=30):
        """Clean up channels that have been inactive for specified days"""
        try:
            cutoff_date = datetime.now().replace(day=datetime.now().day - days_inactive)
            
            result = self.channels.update_many(
                {
                    'last_activity': {'$lt': cutoff_date},
                    'is_active': True
                },
                {
                    '$set': {
                        'is_active': False,
                        'cleanup_date': datetime.now()
                    }
                }
            )
            
            logger.info(f"🧹 Cleaned up {result.modified_count} inactive channels")
            return result.modified_count
            
        except Exception as e:
            logger.error(f"Cleanup error: {e}")
            return 0
    
    def close(self):
        """Close MongoDB connection"""
        if self.client:
            self.client.close()
            logger.info("MongoDB connection closed.")
