#ifdef _WIN32
#include "winscope/collector.hpp"
#include "winscope/math.hpp"
#define WIN32_LEAN_AND_MEAN
#define NOMINMAX
#include <windows.h>
#include <tlhelp32.h>
#include <psapi.h>
#include <pdh.h>
#include <pdhmsg.h>
#include <map>
#include <sstream>
namespace winscope {
namespace {
class Handle {
    HANDLE h_;
public:
    explicit Handle(HANDLE h):h_(h){}
    ~Handle(){if(h_ && h_!=INVALID_HANDLE_VALUE) CloseHandle(h_);}
    Handle(const Handle&)=delete; Handle& operator=(const Handle&)=delete;
    HANDLE get() const{return h_;}
    explicit operator bool()const{return h_ && h_!=INVALID_HANDLE_VALUE;}
};
std::uint64_t ticks(FILETIME t){return (static_cast<std::uint64_t>(t.dwHighDateTime)<<32)|t.dwLowDateTime;}
std::string utf8(const wchar_t* text){
    int n=WideCharToMultiByte(CP_UTF8,0,text,-1,nullptr,0,nullptr,nullptr);
    if(n<=1) return "";
    std::string value(static_cast<std::size_t>(n),'\0');
    WideCharToMultiByte(CP_UTF8,0,text,-1,value.data(),n,nullptr,nullptr); value.pop_back(); return value;
}
std::string error_text(const char* api,DWORD error){return std::string(api)+" error="+std::to_string(error);}
void issue(Sample& s,const std::string& message){s.status="partial"; if(!s.error.empty())s.error+="; ";s.error+=message;}
void issue(ProcessSample& s,const std::string& message){s.status="partial";if(!s.error.empty())s.error+="; ";s.error+=message;}
struct Previous {std::uint64_t created{}, cpu{}, read{}, write{}; bool io_valid{}; Clock::time_point at;};
class WindowsCollector final:public Collector {
    bool processes_;
    unsigned processors_;
    std::optional<CpuTimes> previous_cpu_;
    std::map<DWORD,Previous> previous_processes_;
    PDH_HQUERY query_{};
    PDH_HCOUNTER read_{},write_{},latency_{};
    std::string disk_setup_error_;
    void add_counter(const wchar_t* path,PDH_HCOUNTER& counter){
        const auto rc=PdhAddEnglishCounterW(query_,path,0,&counter);
        if(rc!=ERROR_SUCCESS){counter=nullptr;disk_setup_error_+=" PDH add="+std::to_string(rc);}
    }
    std::optional<double> disk_value(PDH_HCOUNTER counter,Sample& s){
        if(!counter) return {};
        PDH_FMT_COUNTERVALUE v{};
        auto rc=PdhGetFormattedCounterValue(counter,PDH_FMT_DOUBLE,nullptr,&v);
        if(rc!=ERROR_SUCCESS || (v.CStatus!=PDH_CSTATUS_VALID_DATA && v.CStatus!=PDH_CSTATUS_NEW_DATA)){
            issue(s,"PDH unavailable rc="+std::to_string(rc)+" status="+std::to_string(v.CStatus));return {};
        }
        return v.doubleValue;
    }
    void processes(Sample& sample){
        Handle snapshot(CreateToolhelp32Snapshot(TH32CS_SNAPPROCESS,0));
        if(!snapshot){issue(sample,error_text("CreateToolhelp32Snapshot",GetLastError()));return;}
        PROCESSENTRY32W entry{};entry.dwSize=sizeof(entry);
        if(!Process32FirstW(snapshot.get(),&entry)){issue(sample,error_text("Process32First",GetLastError()));return;}
        std::map<DWORD,Previous> current;
        do {
            if(entry.th32ProcessID==0) continue; // Idle process isn't an ordinary process.
            ProcessSample p;p.pid=entry.th32ProcessID;p.name=utf8(entry.szExeFile);
            Handle limited(OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION,FALSE,p.pid));
            if(!limited){const auto e=GetLastError();p.status=e==ERROR_ACCESS_DENIED ? "access_denied":"unavailable";
                p.error=error_text("OpenProcess",e);sample.processes.push_back(std::move(p));continue;}
            FILETIME created{},exit{},kernel{},user{};
            if(GetProcessTimes(limited.get(),&created,&exit,&kernel,&user)){
                p.created=ticks(created);
                Previous prev;prev.created=*p.created;prev.cpu=ticks(kernel)+ticks(user);prev.at=Clock::now();
                IO_COUNTERS io{};
                if(GetProcessIoCounters(limited.get(),&io)){prev.read=io.ReadTransferCount;prev.write=io.WriteTransferCount;prev.io_valid=true;}
                else issue(p,error_text("GetProcessIoCounters",GetLastError()));
                auto old=previous_processes_.find(p.pid);
                if(old!=previous_processes_.end() && old->second.created==prev.created){
                    const auto& b=old->second;
                    p.cpu=process_cpu(b.cpu,prev.cpu,std::chrono::duration<double>(prev.at-b.at).count(),processors_);
                    if(prev.io_valid && b.io_valid && prev.read>=b.read && prev.write>=b.write){
                        p.read_delta=prev.read-b.read;p.write_delta=prev.write-b.write;
                    }
                    if(!p.cpu)issue(p,"CPU delta unavailable");
                } else issue(p,"Process CPU/I/O baseline initialization");
                current.emplace(p.pid,prev);
            } else issue(p,error_text("GetProcessTimes",GetLastError()));
            Handle memory(OpenProcess(PROCESS_QUERY_INFORMATION|PROCESS_VM_READ,FALSE,p.pid));
            if(memory){
                PROCESS_MEMORY_COUNTERS_EX mem{};mem.cb=sizeof(mem);
                if(GetProcessMemoryInfo(memory.get(),reinterpret_cast<PROCESS_MEMORY_COUNTERS*>(&mem),sizeof(mem))){
                    p.working_set=mem.WorkingSetSize;p.private_bytes=mem.PrivateUsage;
                } else issue(p,error_text("GetProcessMemoryInfo",GetLastError()));
            } else issue(p,error_text("OpenProcess(memory)",GetLastError()));
            sample.processes.push_back(std::move(p));
        } while(Process32NextW(snapshot.get(),&entry));
        const auto end_error=GetLastError();
        if(end_error!=ERROR_NO_MORE_FILES) issue(sample,error_text("Process32Next",end_error));
        previous_processes_=std::move(current);
    }
public:
    explicit WindowsCollector(bool processes):processes_(processes),processors_(GetActiveProcessorCount(ALL_PROCESSOR_GROUPS)){
        if(!processors_) processors_=1;
        auto rc=PdhOpenQueryW(nullptr,0,&query_);
        if(rc!=ERROR_SUCCESS){disk_setup_error_="PdhOpenQuery error="+std::to_string(rc);query_=nullptr;return;}
        add_counter(L"\\PhysicalDisk(_Total)\\Disk Read Bytes/sec",read_);
        add_counter(L"\\PhysicalDisk(_Total)\\Disk Write Bytes/sec",write_);
        add_counter(L"\\PhysicalDisk(_Total)\\Avg. Disk sec/Transfer",latency_);
    }
    ~WindowsCollector()override{if(query_)PdhCloseQuery(query_);}
    Sample collect(std::int64_t sequence,std::int64_t elapsed)override{
        Sample s;s.sequence=sequence;s.utc_ms=utc_ms();s.elapsed_ms=elapsed;
        FILETIME idle{},kernel{},user{};
        if(processors_>64) issue(s,"System CPU unsupported above 64 logical processors (processor groups)");
        else if(GetSystemTimes(&idle,&kernel,&user)){
            CpuTimes now{ticks(idle),ticks(kernel),ticks(user)};
            if(previous_cpu_)s.cpu=cpu_percent(*previous_cpu_,now);
            previous_cpu_=now;
            if(!s.cpu)issue(s,"CPU baseline/delta unavailable");
        }else issue(s,error_text("GetSystemTimes",GetLastError()));
        MEMORYSTATUSEX mem{};mem.dwLength=sizeof(mem);
        if(GlobalMemoryStatusEx(&mem)){s.memory_total=mem.ullTotalPhys;s.memory_available=mem.ullAvailPhys;}
        else issue(s,error_text("GlobalMemoryStatusEx",GetLastError()));
        if(!disk_setup_error_.empty())issue(s,disk_setup_error_);
        if(query_){
            const auto rc=PdhCollectQueryData(query_);
            if(rc==ERROR_SUCCESS){
                s.disk_read_bps=disk_value(read_,s);s.disk_write_bps=disk_value(write_,s);
                s.disk_latency_ms=disk_value(latency_,s);if(s.disk_latency_ms)*s.disk_latency_ms*=1000.0;
            }else issue(s,"PdhCollectQueryData error="+std::to_string(rc));
        }
        if(processes_)processes(s);
        return s;
    }
};
}
std::unique_ptr<Collector> make_windows_collector(bool processes){return std::make_unique<WindowsCollector>(processes);}
}
#endif
