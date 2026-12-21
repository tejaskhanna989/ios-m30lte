#!/usr/bin/env python3
"""
v66 Log Analysis Script
Analyzes diagnostic logs from v66 UI presentation test
"""

import re
import os
import sys
from datetime import datetime
from collections import defaultdict

class V66LogAnalyzer:
    def __init__(self, log_file, pstore_dir):
        self.log_file = log_file
        self.pstore_dir = pstore_dir
        self.sweet_messages = []
        self.boot_phases = {}
        self.errors = []
        self.warnings = []
        
    def analyze_logs(self):
        """Main analysis function"""
        print("=== v66 Log Analysis Started ===")
        
        # Analyze main log file
        self._analyze_main_log()
        
        # Analyze pstore logs
        self._analyze_pstore_logs()
        
        # Generate report
        self._generate_report()
        
    def _analyze_main_log(self):
        """Analyze the main test log file"""
        print("Analyzing main log file...")
        
        if not os.path.exists(self.log_file):
            print(f"Error: Log file {self.log_file} not found")
            return
        
        with open(self.log_file, 'r') as f:
            lines = f.readlines()
        
        # Parse boot phases
        phase_pattern = r'Apple Logo: (.*)'
        springboard_pattern = r'SpringBoard: (.*)'
        lockscreen_pattern = r'Lock Screen: (.*)'
        crash_pattern = r'Crash Detected: (.*)'
        
        for line in lines:
            # Check for boot phases
            if 'Apple Logo:' in line:
                match = re.search(phase_pattern, line)
                if match:
                    self.boot_phases['apple_logo'] = match.group(1).strip()
            
            if 'SpringBoard:' in line:
                match = re.search(springboard_pattern, line)
                if match:
                    self.boot_phases['springboard'] = match.group(1).strip()
            
            if 'Lock Screen:' in line:
                match = re.search(lockscreen_pattern, line)
                if match:
                    self.boot_phases['lockscreen'] = match.group(1).strip()
            
            if 'Crash Detected:' in line:
                match = re.search(crash_pattern, line)
                if match:
                    self.boot_phases['crash'] = match.group(1).strip()
            
            # Check for SWEET UI messages
            sweet_pattern = r'\[SWEET UI\] (.*)'
            match = re.search(sweet_pattern, line)
            if match:
                self.sweet_messages.append({
                    'timestamp': datetime.now(),
                    'message': match.group(1).strip()
                })
    
    def _analyze_pstore_logs(self):
        """Analyze pstore logs for diagnostic messages"""
        print("Analyzing pstore logs...")
        
        if not os.path.exists(self.pstore_dir):
            print(f"Warning: pstore directory {self.pstore_dir} not found")
            return
        
        # Look for pstore files
        pstore_files = []
        for file in os.listdir(self.pstore_dir):
            if file.startswith('dmesg') or file.endswith('.log'):
                pstore_files.append(os.path.join(self.pstore_dir, file))
        
        for pstore_file in pstore_files:
            if os.path.isfile(pstore_file):
                self._analyze_pstore_file(pstore_file)
    
    def _analyze_pstore_file(self, pstore_file):
        """Analyze individual pstore file"""
        try:
            with open(pstore_file, 'r') as f:
                content = f.read()
            
            # Extract SWEET UI messages
            sweet_pattern = r'\[SWEET UI\] (.*)'
            matches = re.findall(sweet_pattern, content)
            
            for match in matches:
                self.sweet_messages.append({
                    'timestamp': datetime.now(),
                    'message': match.strip(),
                    'source': os.path.basename(pstore_file)
                })
            
            # Check for errors
            error_patterns = [
                r'ERROR',
                r'FATAL',
                r'PANIC',
                r'CRASH',
                r'ASSERTION FAILED'
            ]
            
            for pattern in error_patterns:
                matches = re.findall(pattern, content, re.IGNORECASE)
                if matches:
                    self.errors.append({
                        'pattern': pattern,
                        'count': len(matches),
                        'source': os.path.basename(pstore_file)
                    })
            
            # Check for warnings
            warning_patterns = [
                r'WARNING',
                r'DEBUG',
                r'NOTICE'
            ]
            
            for pattern in warning_patterns:
                matches = re.findall(pattern, content, re.IGNORECASE)
                if matches:
                    self.warnings.append({
                        'pattern': pattern,
                        'count': len(matches),
                        'source': os.path.basename(pstore_file)
                    })
        
        except Exception as e:
            print(f"Error analyzing {pstore_file}: {e}")
    
    def _generate_report(self):
        """Generate analysis report"""
        print("Generating analysis report...")
        
        report_file = "v66_log_analysis_report.md"
        
        with open(report_file, 'w') as f:
            f.write("# v66 Log Analysis Report\n\n")
            f.write(f"Generated: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n\n")
            
            # Boot phases summary
            f.write("## Boot Phases Summary\n\n")
            f.write("| Phase | Status |\n")
            f.write("|-------|--------|\n")
            
            phase_status = {
                'apple_logo': self.boot_phases.get('apple_logo', 'Not Reached'),
                'springboard': self.boot_phases.get('springboard', 'Not Reached'),
                'lockscreen': self.boot_phases.get('lockscreen', 'Not Reached'),
                'crash': self.boot_phases.get('crash', 'No')
            }
            
            for phase, status in phase_status.items():
                f.write(f"| {phase.replace('_', ' ').title()} | {status} |\n")
            
            f.write("\n")
            
            # SWEET UI messages analysis
            f.write("## SWEET UI Messages Analysis\n\n")
            f.write(f"Total SWEET UI messages found: {len(self.sweet_messages)}\n\n")
            
            if self.sweet_messages:
                f.write("### Message Categories\n\n")
                
                # Categorize messages
                categories = defaultdict(list)
                for msg in self.sweet_messages:
                    category = self._categorize_message(msg['message'])
                    categories[category].append(msg)
                
                for category, messages in categories.items():
                    f.write(f"#### {category}\n\n")
                    f.write(f"Count: {len(messages)}\n\n")
                    
                    # Show sample messages
                    sample_messages = messages[:5]  # Show first 5 messages
                    for msg in sample_messages:
                        f.write(f"- {msg['message']}\n")
                    
                    if len(messages) > 5:
                        f.write(f"- ... and {len(messages) - 5} more messages\n")
                    
                    f.write("\n")
            
            # Error analysis
            if self.errors:
                f.write("## Error Analysis\n\n")
                for error in self.errors:
                    f.write(f"- **{error['pattern']}:** {error['count']} occurrences in {error['source']}\n")
                f.write("\n")
            
            # Warning analysis
            if self.warnings:
                f.write("## Warning Analysis\n\n")
                for warning in self.warnings:
                    f.write(f"- **{warning['pattern']}:** {warning['count']} occurrences in {warning['source']}\n")
                f.write("\n")
            
            # UI presentation assessment
            f.write("## UI Presentation Assessment\n\n")
            
            # Check for specific UI-related messages
            ui_messages = [msg for msg in self.sweet_messages if self._is_ui_related(msg['message'])]
            f.write(f"UI-related messages: {len(ui_messages)}\n\n")
            
            if ui_messages:
                f.write("### UI Message Categories\n\n")
                
                ui_categories = defaultdict(list)
                for msg in ui_messages:
                    category = self._categorize_ui_message(msg['message'])
                    ui_categories[category].append(msg)
                
                for category, messages in ui_categories.items():
                    f.write(f"#### {category}\n\n")
                    f.write(f"Count: {len(messages)}\n\n")
                    
                    for msg in messages[:3]:  # Show first 3 messages
                        f.write(f"- {msg['message']}\n")
                    
                    f.write("\n")
            
            # Recommendations
            f.write("## Recommendations\n\n")
            
            if self.boot_phases.get('lockscreen') == 'Not Reached':
                f.write("❌ **Lock screen not displayed**\n")
                f.write("- Investigate framebuffer commit issues\n")
                f.write("- Check SpringBoardUI assertion handling\n")
                f.write("- Verify lockscreen authentication process\n\n")
            else:
                f.write("✅ **Lock screen displayed successfully**\n\n")
            
            if self.boot_phases.get('crash') != 'No':
                f.write("❌ **Crash detected**\n")
                f.write("- Investigate crash causes\n")
                f.write("- Check error logs for specific issues\n\n")
            else:
                f.write("✅ **No crashes detected**\n\n")
            
            if len(self.sweet_messages) > 0:
                f.write("✅ **Diagnostic messages present**\n")
                f.write("- UI presentation tracking is working\n")
                f.write("- System can provide detailed diagnostics\n\n")
            else:
                f.write("❌ **No diagnostic messages found**\n")
                f.write("- Check if diagnostic patches were applied correctly\n\n")
            
            f.write("## Next Steps\n\n")
            
            if self.boot_phases.get('lockscreen') == 'Not Reached':
                f.write("1. **Further UI investigation needed**\n")
                f.write("   - Analyze framebuffer commit sequence\n")
                f.write("   - Check SpringBoardUI assertion handling\n")
                f.write("   - Verify lockscreen authentication process\n\n")
            
            if self.boot_phases.get('crash') != 'No':
                f.write("2. **Address crash issues**\n")
                f.write("   - Review error logs for specific causes\n")
                f.write("   - Implement crash prevention measures\n\n")
            
            f.write("3. **Continue diagnostics**\n")
            f.write("   - Monitor system resources\n")
            f.write("   - Check service availability\n")
            f.write("   - Verify user interaction capabilities\n\n")
        
        print(f"Analysis report generated: {report_file}")
    
    def _categorize_message(self, message):
        """Categorize SWEET UI message"""
        if 'FB' in message or 'framebuffer' in message.lower():
            return "Framebuffer"
        elif 'SpringBoard' in message:
            return "SpringBoard"
        elif 'Lockscreen' in message or 'auth' in message.lower():
            return "Lockscreen"
        elif 'UI' in message or 'presentation' in message.lower():
            return "UI Presentation"
        elif 'Display' in message:
            return "Display"
        elif 'Power' in message:
            return "Power"
        else:
            return "Other"
    
    def _is_ui_related(self, message):
        """Check if message is UI-related"""
        ui_keywords = ['FB', 'framebuffer', 'SpringBoard', 'Lockscreen', 'UI', 'presentation', 'Display', 'Power']
        return any(keyword in message for keyword in ui_keywords)
    
    def _categorize_ui_message(self, message):
        """Categorize UI-specific message"""
        if 'FB' in message or 'framebuffer' in message.lower():
            return "Framebuffer Operations"
        elif 'SpringBoard' in message:
            return "SpringBoard Operations"
        elif 'Lockscreen' in message or 'auth' in message.lower():
            return "Lockscreen Operations"
        elif 'Presentation' in message or 'State' in message:
            return "UI Presentation"
        else:
            return "UI Other"

def main():
    if len(sys.argv) < 3:
        print("Usage: python3 analyze_logs.py <log_file> <pstore_dir>")
        sys.exit(1)
    
    log_file = sys.argv[1]
    pstore_dir = sys.argv[2]
    
    analyzer = V66LogAnalyzer(log_file, pstore_dir)
    analyzer.analyze_logs()

if __name__ == "__main__":
    main()