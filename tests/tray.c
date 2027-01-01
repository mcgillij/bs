// Test the exported protocol over an isolated local peer connection.
// No graphical session, user bus, or Waybar process required.
#include <assert.h>
#include <stdlib.h>
#include <sys/socket.h>
#include <unistd.h>
#include "../desktop/tray.c"

static sd_bus *peer;
static sd_bus_message *response;
static int present = 1;

static int accept_registration(sd_bus_message *m, void *data, sd_bus_error *error) {
    const char *path;
    assert(sd_bus_message_read(m,"s",&path) > 0 && !strcmp(path,ITEM));
    return sd_bus_reply_method_return(m,"");
}

static int host_property(sd_bus *b, const char *p, const char *iface, const char *key,
                         sd_bus_message *reply, void *data, sd_bus_error *error) {
    return sd_bus_message_append(reply,"b",present);
}

static const sd_bus_vtable mock_watcher[] = {
    SD_BUS_VTABLE_START(0),
    SD_BUS_METHOD("RegisterStatusNotifierItem","s","",accept_registration,PUBLIC),
    SD_BUS_PROPERTY("IsStatusNotifierHostRegistered","b",host_property,0,0),
    SD_BUS_VTABLE_END
};

static int capture(sd_bus_message *reply, void *data, sd_bus_error *error) {
    if (sd_bus_message_is_method_error(reply,NULL)) {
        fprintf(stderr,"%s\n",sd_bus_message_get_error(reply)->message);
        abort();
    }
    response = sd_bus_message_ref(reply);
    return 1;
}

static void step(void) {
    assert(sd_bus_process(bus,NULL) >= 0);
    assert(sd_bus_process(peer,NULL) >= 0);
}

#define CALL(path,iface,method,...) do { \
    response = sd_bus_message_unref(response); \
    assert(sd_bus_call_method_async(peer,NULL,NULL,path,iface,method,capture,NULL,__VA_ARGS__) >= 0); \
    for(int n=0;n<512 && !response;n++) step(); \
    assert(response); \
} while(0)

static int updates;
static int icon_signal(sd_bus_message *m, void *data, sd_bus_error *error) {
    updates++;
    return 0;
}

static int tooltip_updates;
static int tooltip_signal(sd_bus_message *m, void *data, sd_bus_error *error) {
    tooltip_updates++;
    return 0;
}

static void check_tooltip(const char *expected) {
    CALL(ITEM,PROPS,"Get","ss",SNI,"ToolTip");
    assert(sd_bus_message_enter_container(response,'v',"(sa(iiay)ss)")>0);
    assert(sd_bus_message_enter_container(response,'r',"sa(iiay)ss")>0);
    assert(sd_bus_message_skip(response,"sa(iiay)s")>0);
    const char *text;
    assert(sd_bus_message_read(response,"s",&text)>0 && !strcmp(text,expected));
}

static void check_icon(uint64_t cpu, int signals, int top, int bottom) {
    blood_storm_tray_update(0,0,1,2,cpu,(const uint8_t *)"Live",4);
    CALL(ITEM,PROPS,"Get","ss",SNI,"IconPixmap");
    int width,height;
    const void *pixels;
    size_t len;
    assert(sd_bus_message_enter_container(response,'v',"a(iiay)")>0);
    assert(sd_bus_message_enter_container(response,'a',"(iiay)")>0);
    assert(sd_bus_message_enter_container(response,'r',"iiay")>0);
    assert(sd_bus_message_read(response,"ii",&width,&height)>0);
    assert(sd_bus_message_read_array(response,'y',&pixels,&len)>0);
    assert(width==32 && height==32 && len==4096);
    const uint8_t *argb = pixels;
    assert(updates == signals);
    assert(argb[0] == 0); // transparent corner
    assert(argb[4*(20*32+6)] == 255); // persistent outline
    assert(argb[4*(12*32+16)] == top);
    assert(argb[4*(23*32+16)] == bottom);
    if (bottom) assert(argb[4*(23*32+16)+1] == 220);
}

int main(void) {
    alarm(5);
    int pair[2];
    assert(!socketpair(AF_UNIX,SOCK_STREAM,0,pair));
    assert(sd_bus_new(&bus) >= 0 && sd_bus_new(&peer) >= 0);
    assert(sd_bus_set_fd(bus,pair[0],pair[0]) >= 0);
    assert(sd_bus_set_fd(peer,pair[1],pair[1]) >= 0);
    sd_id128_t id;
    assert(sd_id128_randomize(&id) >= 0);
    assert(sd_bus_set_server(peer,1,id) >= 0);
    assert(sd_bus_set_anonymous(peer,1) >= 0);
    assert(export_objects() >= 0);
    assert(sd_bus_add_object_vtable(peer,NULL,WATCH_PATH,WATCHER,mock_watcher,NULL) >= 0);
    assert(sd_bus_start(peer) >= 0 && sd_bus_start(bus) >= 0);
    register_item();
    for (int i=0; i<512 && !blood_storm_tray_ready(); i++) step();
    assert(blood_storm_tray_ready());
    assert(!strcmp(labels[REFRESH],"Refresh now"));
    CALL(ITEM,PROPS,"GetAll","s",SNI);
    assert(sd_bus_message_has_signature(response,"a{sv}"));
    assert(sd_bus_match_signal(peer,NULL,NULL,ITEM,SNI,"NewIcon",icon_signal,NULL)>=0);
    assert(sd_bus_match_signal(peer,NULL,NULL,ITEM,SNI,"NewToolTip",tooltip_signal,NULL)>=0);
    check_icon(0,0,0,0);
    check_icon(500,1,0,255);
    check_icon(501,1,0,255);
    check_icon(1000,2,255,255);
    check_icon(0,3,0,0);
    CALL(ITEM,SNI,"Activate","ii",12,14);
    assert(blood_storm_tray_next(0)==TOGGLE);
    blood_storm_tray_update(1,1,5,10,0,(const uint8_t *)"Paused",6);
    check_tooltip("Paused");
    int base = tooltip_updates;
    // Drop a multi-byte scalar across the truncation offset (508).
    uint8_t longtip[600];
    memset(longtip,'a',sizeof longtip);
    longtip[507] = 0xe2;
    longtip[508] = 0x82;
    longtip[509] = 0xac;
    char expected[511];
    memset(expected,'a',507);
    memcpy(expected + 507,"...",4);
    blood_storm_tray_update(0,0,1,2,0,longtip,sizeof longtip);
    check_tooltip(expected);
    assert(tooltip_updates == base + 1);
    assert(strlen(tooltip) == 510);
    // The same oversized payload is unchanged after truncation.
    blood_storm_tray_update(0,0,1,2,0,longtip,sizeof longtip);
    check_tooltip(expected);
    assert(tooltip_updates == base + 1);
    // A later update replaces the truncated value and emits again.
    blood_storm_tray_update(0,0,1,2,0,(const uint8_t *)"Fresh",5);
    check_tooltip("Fresh");
    assert(tooltip_updates == base + 2);
    CALL(MENU,DBM,"GetLayout","iias",0,-1,0);
    assert(sd_bus_message_has_signature(response,"u(ia{sv}av)"));
    CALL(MENU,DBM,"GetGroupProperties","aias",2,1,2,0);
    assert(sd_bus_message_has_signature(response,"a(ia{sv})"));
    CALL(MENU,DBM,"AboutToShow","i",0);
    for(int i=TOGGLE;i<=QUIT;i++) {
        CALL(MENU,DBM,"Event","isvu",i,"clicked","i",0,1u);
        assert(blood_storm_tray_next(0)==i);
    }
    CALL(MENU,DBM,"EventGroup","a(isvu)",1,PAUSE,"clicked","i",0,1u);
    assert(blood_storm_tray_next(0)==PAUSE);
    CALL(MENU,DBM,"EventGroup","a(isvu)",1,REFRESH,"clicked","i",0,1u);
    assert(blood_storm_tray_next(0)==REFRESH);
    present = 0;
    query_host(NULL,NULL,NULL);
    for(int i=0;i<512 && blood_storm_tray_ready();i++) step();
    assert(!blood_storm_tray_ready());
    register_item();
    present = 1;
    for(int i=0;i<512 && !blood_storm_tray_ready();i++) step();
    assert(blood_storm_tray_ready());
    sd_bus_message_unref(response);
    sd_bus_close_unref(peer);
    assert(blood_storm_tray_next(100) == -1 && !blood_storm_tray_ready());
    blood_storm_tray_close();
    puts("Tray protocol passed");
}
