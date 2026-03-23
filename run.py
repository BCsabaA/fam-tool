from app import create_app

app = create_app()

if __name__ == '__main__':
    # Itt is látni fogjuk a debug mód állapotát induláskor
    import os
    is_debug = os.environ.get('SMART_DEBUG', 'False').lower() in ('true', '1', 't', 'yes')
    print(f"[*] Starting Family App... (Smart Debug Mode: {'ON' if is_debug else 'OFF'})")
    
    app.run(host='0.0.0.0', port=5000, debug=True)