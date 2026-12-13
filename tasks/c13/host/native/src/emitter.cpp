#include "arena.hpp"
#include <algorithm>
#include <unordered_set>

namespace warehouse {
namespace {
std::string quoted(std::string_view text,char start,char end) {
    std::string out(1,start);
    for(char c:text){out+=c;if(c==end)out+=c;}
    out+=end;
    return out;
}
class Emitter {
    const Arena& a_;
    Dialect dst_;
    bool legacy_bq_;
    int depth_=0;
    std::string read_,write_;
    std::string field(Id n,std::string_view role){return sql(a_.get(n,role));}
    bool flag(Id n,std::string_view r) const {Id v=a_.get(n,r);return v!=missing && a_.value(v)=="true";}
    std::string joined(Id list,std::string_view sep=", ") {
        std::string out;
        const Id count=a_.count(list);
        for(Id index=0;index<count;++index) {
            if(index)out+=sep;
            out+=sql(a_.member(list,index).second);
        }
        return out;
    }
    void append(std::string& out,Id n,std::string_view role,std::string_view prefix) {
        Id id=a_.get(n,role);
        if(id!=missing){out+=prefix;out+=sql(id);}
    }
    std::string optional(Id n,std::string_view role,std::string_view prefix){
        std::string out;append(out,n,role,prefix);return out;
    }
public:
    Emitter(const Arena& a,std::string_view d,bool revised):a_(a),dst_(Dialect::get(d)),legacy_bq_(!revised&&a.dialect=="bigquery"&&dst_.name=="duckdb"),read_(a.dialect),write_(dst_.name){}
    std::string sql(Id id){
        if(id==missing) return {};
        if(++depth_>650)throw std::length_error("SQL generation depth");
        struct Guard{int& d;~Guard(){--d;}} guard{depth_};
        auto k=a_.kind(id);
        auto x=[&]{return field(id,"this");};
        auto y=[&]{return field(id,"expression");};
        auto rest=[&]{return joined(a_.get(id,"expressions"));};
        if(k=="#list")return joined(id);
        if(!k.empty() && k.front()=='#')return std::string(a_.value(id));
        if(k=="Identifier") {
            std::string s=x();
            if(!flag(id,"quoted"))return s;
            return dst_.name=="tsql"?quoted(s,'[',']'):quoted(s,dst_.quote,dst_.quote);
        }
        if(k=="Literal"){
            auto val=x();if(!flag(id,"is_string"))return val;
            if(dst_.backslash){
                std::string escaped;
                for(char c:val){if(c=='\\')escaped+='\\';escaped+=c;}
                val=std::move(escaped);
            }
            return quoted(val,'\'','\'');
        }
        if(k=="Boolean")return upper(x());
        if(k=="Null")return "NULL";
        if(k=="Star")return "*";
        if(k=="Column"||k=="Table"){
            std::string s;
            for(auto r:{"catalog","db","table","this"}) {
                Id f=a_.get(id,r);
                if(f!=missing){if(!s.empty())s+=".";s+=sql(f);}
            }
            append(s,id,"alias"," AS ");return s;
        }
        if(k=="Alias")return x()+" AS "+field(id,"alias");
        if(k=="TableAlias"){auto s=x();Id cols=a_.get(id,"columns");if(cols!=missing&&write_!="sqlite")s+=" ("+sql(cols)+")";return s;}
        if(k=="Paren"||k=="Subquery")return "("+x()+")"+optional(id,"alias"," AS ");
        if(k=="With")return std::string("WITH ")+(flag(id,"recursive")?"RECURSIVE ":"")+rest();
        if(k=="CTE"){
            auto mode=a_.get(id,"materialized");
            return field(id,"alias")+" AS "+(mode==missing?"":flag(id,"materialized")?"MATERIALIZED ":"NOT MATERIALIZED ")+"("+x()+")";
        }
        if(k=="Ordinality")return x()+" WITH ORDINALITY"+optional(id,"alias"," AS ");
        if(k=="PivotRelation"){
            std::string base=x();
            // SQLGlot 25's SQLite and Postgres generators omit unsupported native pivot clauses.
            if(write_=="sqlite"||write_=="postgres")return base;
            auto operation=flag(id,"reverse")?" UNPIVOT":" PIVOT";
            return base+operation+optional(id,"nulls"," ")+(a_.get(id,"nulls")==missing?"":" NULLS")+
               "("+rest()+" FOR "+field(id,"field")+" IN ("+field(id,"axis")+")"+
               (a_.get(id,"default")==missing?"":" DEFAULT ON NULL ("+field(id,"default")+")")+")"+optional(id,"alias"," AS ");
        }
        if(k=="National")return "N"+quoted(x(),'\'','\'');
        if(k=="Tuple")return "("+rest()+")";
        if(k=="Values"){
            auto rows="VALUES "+rest();
            return (write_=="spark"||write_=="databricks"?rows:"("+rows+")")+optional(id,"alias"," AS ");
        }
        if(k=="Dot")return x()+"."+y();
        if(k=="TableFunction"){
            auto func=a_.get(id,"this");
            auto fn=upper(a_.value(a_.get(func,"this")));
            auto base=x(),alias=field(id,"alias");
            if(fn=="UNNEST"&&write_=="spark")base="EXPLODE("+joined(a_.get(func,"expressions"))+")";
            if(fn=="UNNEST"&&read_=="bigquery"&&a_.get(id,"alias")!=missing){
                if(write_=="sqlite")alias="_t0";
                else if(write_=="postgres"||write_=="duckdb")alias="_t0("+alias+")";
            }
            auto db=field(id,"db");
            return (db.empty()?"":db+".")+base+(alias.empty()?"":" AS "+alias);
        }
        if(k=="Kwarg")return x()+" => "+y();
        if(k=="Arrow")return x()+" -> "+y();
        if(k=="Escape"||k=="Collate")return x()+" "+upper(k)+" "+y();
        if(k=="SimilarTo")return x()+" SIMILAR TO "+y();
        if(k=="RegexpExtract")return "REGEXP_EXTRACT("+rest()+")";
        if(k=="UnixMillis"){
            if(write_=="spark"||write_=="bigquery")return "TIMESTAMP_MILLIS("+x()+")";
            return "EPOCH_MS("+x()+")";
        }
        if(k=="HashBytes"){
            auto algo=upper(a_.name(a_.get(id,"this")));
            if(algo.starts_with("SHA2_")){
                auto bits=algo.substr(5);
                if(write_=="spark")return "SHA2("+y()+", "+bits+")";
                return "SHA"+bits+"("+y()+")";
            }
            return algo+"("+y()+")";
        }
        if(k=="ToDate"&&y().empty())return write_=="sqlite"?"DATE("+x()+")":"CAST("+x()+" AS DATE)";
        if(k=="ToDate")return "TO_DATE("+x()+", "+y()+")";
        if(k=="Pow")return write_=="postgres"?x()+" ^ "+y():"POWER("+x()+", "+y()+")";
        if(k=="GroupConcat"){
            auto arg=x(),sep=field(id,"separator"),order=field(id,"order"),overflow=field(id,"overflow");
            if(sep.empty())sep="','";
            if(write_=="sqlite")return "GROUP_CONCAT("+arg+", "+sep+")";
            if(write_=="postgres")return "STRING_AGG("+arg+", "+sep+(order.empty()?"":" "+order)+")";
            return "GROUP_CONCAT("+arg+(order.empty()?"":" "+order)+", "+sep+
                (write_=="spark"&&!overflow.empty()?", "+overflow:"")+")";
        }
        if(k=="DateTrunc"){
            auto unit=upper(a_.name(a_.get(id,"unit")));
            if(write_=="bigquery")return "TIMESTAMP_TRUNC("+x()+", "+unit+")";
            if(write_=="sqlite"&&unit=="MONTH")return "DATE("+x()+", 'start of month')";
            return "DATE_TRUNC('"+unit+"', "+x()+")";
        }
        if(k=="DateDiff"||k=="TimestampDiff"){
            auto unit=upper(a_.name(a_.get(id,"unit")));
            auto start=y(),end=x();
            if(read_=="tsql"){
                auto as_timestamp=[&](Id n,std::string v){
                    return a_.kind(n)=="Cast"?"CAST("+field(n,"this")+" AS TIMESTAMP)":"CAST("+v+" AS TIMESTAMP)";
                };
                start=as_timestamp(a_.get(id,"expression"),start);end=as_timestamp(a_.get(id,"this"),end);
            }
            if(read_=="starrocks"&&write_=="duckdb"){start="CAST("+start+" AS DATE)";end="CAST("+end+" AS DATE)";}
            if(write_=="spark")return std::string(k=="DateDiff"?"DATEDIFF(":"TIMESTAMPDIFF(")+unit+", "+start+", "+end+")";
            if(write_=="duckdb")return "DATE_DIFF('"+unit+"', "+start+", "+end+")";
            if(k=="TimestampDiff")return "TIMESTAMPDIFF("+end+", "+start+", "+unit+")";
            if(write_=="sqlite"){
                auto delta="(JULIANDAY("+end+") - JULIANDAY("+start+"))";
                if(unit=="YEAR")delta+=" / 365.0";else if(unit=="MONTH")delta+=" / 30.0";else if(unit=="WEEK")delta+=" / 7.0";
                else if(unit=="HOUR")delta+=" * 24.0";else if(unit=="MINUTE")delta+=" * 1440.0";else if(unit=="SECOND")delta+=" * 86400.0";
                return "CAST("+delta+" AS INTEGER)";
            }
            auto first="CAST("+start+" AS TIMESTAMP)",last="CAST("+end+" AS TIMESTAMP)";
            if(unit=="YEAR"||unit=="MONTH")return "CAST(EXTRACT("+lower(unit)+" FROM AGE("+last+", "+first+")) AS BIGINT)";
            auto delta="EXTRACT(epoch FROM "+last+" - "+first+")";
            if(unit=="DAY")delta+=" / 86400";else if(unit=="HOUR")delta+=" / 3600";else if(unit=="MINUTE")delta+=" / 60";
            return "CAST("+delta+" AS BIGINT)";
        }
        if(k=="TimeToStr"||k=="StrToTime"||k=="StrToDate"){
            auto raw=a_.name(a_.get(id,"format"));
            std::string fmt;
            static const std::unordered_map<char,std::pair<std::string,std::string>> formats={
                {'Y',{"YYYY","yyyy"}},{'y',{"YY","yy"}},{'m',{"MM","MM"}},{'c',{"FMMM","M"}},
                {'d',{"DD","dd"}},{'e',{"FMDD","d"}},{'H',{"HH24","HH"}},{'i',{"MI","mm"}},
                {'M',{"MI","mm"}},{'S',{"SS","ss"}},{'s',{"SS","ss"}},{'f',{"US","SSSSSS"}},
                {'a',{"Dy","EEE"}},{'b',{"Mon","MMM"}},{'j',{"DDD","DDD"}}};
            for(size_t i=0;i<raw.size();++i){
                if(raw[i]=='%'&&i+1<raw.size()){
                    char code=raw[++i];auto it=formats.find(code);
                    if(it!=formats.end()&&(write_=="spark"||write_=="postgres"))fmt+=write_=="spark"?it->second.second:it->second.first;
                    else {fmt+='%';fmt+=code=='i'?'M':code=='s'?'S':code;}
                }else fmt+=raw[i];
            }
            auto format=quoted(fmt,'\'','\'');
            bool print=k=="TimeToStr";
            std::string f=write_=="postgres"?(print?"TO_CHAR":k=="StrToDate"?"TO_DATE":"TO_TIMESTAMP"):
                          write_=="spark"?(print?"DATE_FORMAT":k=="StrToDate"?"TO_DATE":"TO_TIMESTAMP"):
                          write_=="duckdb"?(print?"STRFTIME":"STRPTIME"):(print?"STRFTIME":"STR_TO_TIME");
            if(write_=="sqlite"&&print)return f+"("+format+", "+x()+")";
            auto out=f+"("+x()+", "+format+")";
            return k=="StrToDate"&&write_=="duckdb"?"CAST("+out+" AS DATE)":out;
        }
        if(k=="StrPosition"){
            if(write_=="spark")return "LOCATE("+y()+", "+x()+")";
            return std::string(write_=="sqlite"?"INSTR(":"STRPOS(")+x()+", "+y()+")";
        }
        if(k=="ParseJSON")return write_=="duckdb"?"JSON("+x()+")":write_=="postgres"?"CAST("+x()+" AS JSON)":write_=="spark"?x():"PARSE_JSON("+x()+")";
        if(k=="JSONExtract"){
            auto path=a_.name(a_.get(id,"expression"));
            if(write_=="spark")return "GET_JSON_OBJECT("+x()+", "+y()+")";
            if(write_=="postgres"){
                std::string parts;
                for(size_t i=1;i<path.size();){
                    if(path[i]=='.'||path[i]=='['||path[i]==']'){++i;continue;}
                    size_t start=i;
                    while(i<path.size()&&path[i]!='.'&&path[i]!='['&&path[i]!=']')++i;
                    parts+=", "+quoted(path.substr(start,i-start),'\'','\'');
                }
                return "JSON_EXTRACT_PATH("+x()+parts+")";
            }
            return x()+" -> "+y();
        }
        if(k=="Trim"){
            auto chars=y(),position=field(id,"position");
            if(chars.empty()){
                auto f=position=="LEADING"?"LTRIM":position=="TRAILING"?"RTRIM":"TRIM";
                return std::string(f)+"("+x()+")";
            }
            if(write_=="duckdb"||write_=="sqlite"){
                auto f=position=="LEADING"?"LTRIM":position=="TRAILING"?"RTRIM":"TRIM";
                return std::string(f)+"("+x()+", "+chars+")";
            }
            return "TRIM("+(position.empty()?"":position+" ")+chars+" FROM "+x()+")";
        }
        if(k=="HexString"||k=="BitString"){
            auto digits=x();
            if(write_=="postgres"||write_=="sqlite")return std::string(k=="HexString"?"x":"b")+quoted(digits,'\'','\'');
            // Convert without a machine-word limit.
            std::string decimal="0";
            for(char chr:digits){
                int carry=chr>='0'&&chr<='9'?chr-'0':std::toupper(static_cast<unsigned char>(chr))-'A'+10;
                int radix=k=="HexString"?16:2;
                if(carry<0||carry>=radix)throw std::invalid_argument("Invalid radix literal");
                for(auto it=decimal.rbegin();it!=decimal.rend();++it){
                    int value=(*it-'0')*radix+carry;
                    *it=char('0'+value%10);carry=value/10;
                }
                while(carry){decimal.insert(decimal.begin(),char('0'+carry%10));carry/=10;}
            }
            return decimal;
        }
        if(k=="Select"){
            std::string s=field(id,"with");if(!s.empty())s+=" ";
            s+="SELECT ";if(a_.get(id,"distinct")!=missing)s+="DISTINCT ";
            s+=rest();append(s,id,"from"," ");
            std::vector<std::string> filters;
            for(Id j:a_.children(a_.get(id,"joins"))){
                auto kind=field(j,"kind");
                auto on=field(j,"on");
                if((kind=="SEMI"||kind=="ANTI")&&(write_=="sqlite"||write_=="postgres")){
                    filters.push_back(std::string(kind=="ANTI"?"NOT EXISTS(":"EXISTS(")+"SELECT 1 FROM "+field(j,"this")+
                                      (on.empty()?"":" WHERE "+on)+")");
                }else if(kind.empty()&&on.empty()&&a_.get(j,"using")==missing&&a_.get(j,"side")==missing)s+=", "+field(j,"this");
                else s+=" "+sql(j);
            }
            auto where=a_.get(id,"where");
            if(filters.empty())append(s,id,"where"," ");
            else{
                if(where!=missing)filters.insert(filters.begin(),"("+field(where,"this")+")");
                s+=" WHERE ";
                for(size_t j=0;j<filters.size();++j){if(j)s+=" AND ";s+=filters[j];}
            }
            for(auto r:{"group","having","qualify"})append(s,id,r," ");
            append(s,id,"windows"," WINDOW ");
            for(auto r:{"order","limit","offset"})append(s,id,r," ");
            return s;
        }
        if(k=="Union"||k=="Except"||k=="Intersect"){
            std::string s=field(id,"with");if(!s.empty())s+=" ";
            return s+x()+" "+upper(k)+(flag(id,"distinct")?" ":" ALL ")+y();
        }
        if(k=="From"||k=="Where"||k=="Having"||k=="Qualify"||k=="Lateral")return upper(k)+" "+x()+optional(id,"alias"," AS ");
        if(k=="Join"){
            std::string s;
            if(a_.get(id,"side")!=missing)s+=field(id,"side")+" ";
            if(a_.get(id,"kind")!=missing)s+=field(id,"kind")+" ";
            s+="JOIN "+x();append(s,id,"on"," ON ");
            if(a_.get(id,"using")!=missing)s+=" USING ("+field(id,"using")+")";
            return s;
        }
        if(k=="Group")return "GROUP BY "+rest()+optional(id,"mode"," WITH ");
        if(k=="Order")return "ORDER BY "+rest();
        if(k=="Limit"||k=="Offset")return upper(k)+" "+y();
        if(k=="Ordered"){
            std::string out=x();if(flag(id,"desc"))out+=" DESC";
            // Use an explicit modifier only when it changes the target's default.
            bool last=write_=="duckdb"||write_=="trino"||write_=="presto"||write_=="clickhouse"||write_=="ledger"||write_=="quarry";
            bool big=write_=="postgres"||write_=="snowflake"||write_=="oracle"||write_=="redshift"||write_=="harbor";
            bool first=flag(id,"nulls_first");
            if(first!=(!last&&(big?flag(id,"desc"):!flag(id,"desc"))))
                out+=first?" NULLS FIRST":" NULLS LAST";
            return out;
        }
        if(k=="Window"){
            bool decl=a_.get(id,"over")==missing && a_.kind(a_.get(id,"this"))=="Identifier";
            std::string s=x()+(decl?" AS ":" OVER ");
            std::string alias=field(id,"alias");
            Id p=a_.get(id,"partition_by"),o=a_.get(id,"order"),f=a_.get(id,"spec");
            if(!alias.empty()&&p==missing&&o==missing&&f==missing&&!decl)return s+alias;
            std::string win=alias;
            if(p!=missing){if(!win.empty())win+=" ";win+="PARTITION BY "+sql(p);}
            if(o!=missing){if(!win.empty())win+=" ";win+=sql(o);}
            if(f!=missing){if(!win.empty())win+=" ";win+=sql(f);}
            return s+"("+win+")";
        }
        if(k=="FrameTokens")return x();
        if(k=="WindowSpec"){
            std::string s=field(id,"kind")+" ";auto end=field(id,"end");
            if(!end.empty())s+="BETWEEN ";
            s+=field(id,"start")+optional(id,"start_side"," ");
            if(!end.empty())s+=" AND "+end+optional(id,"end_side"," ");
            return s;
        }
        if(k=="Neg")return "-"+x();
        if(k=="Not"){
            Id c=a_.get(id,"this");
            if(a_.kind(c)=="Is")return field(c,"this")+" IS NOT "+field(c,"expression");
            return "NOT "+x();
        }
        if(k=="Between")return x()+" BETWEEN "+field(id,"low")+" AND "+field(id,"high");
        if(k=="In"){
            Id sub=a_.get(id,"query");
            return x()+" IN "+(sub==missing?"("+rest()+")":sql(sub));
        }
        static const std::unordered_map<std::string_view,std::string_view> ops={
            {"EQ","="},{"NEQ","<>"},{"GT",">"},{"GTE",">="},{"LT","<"},{"LTE","<="},{"Is","IS"},
            {"And","AND"},{"Or","OR"},{"Add","+"},{"Sub","-"},{"Mul","*"},{"Div","/"},
            {"Mod","%"},{"DPipe","||"},{"Like","LIKE"},{"ILike","ILIKE"}};
        auto op=ops.find(k);if(op!=ops.end())return x()+" "+std::string(op->second)+" "+y();
        if(k=="IntDiv"){
            if(write_=="duckdb"||write_=="ledger")return x()+" // "+y();
            if(write_=="bigquery")return "DIV("+x()+", "+y()+")";
            return "CAST("+x()+" / "+y()+" AS INTEGER)";
        }
        if(k=="ColumnDef")return x()+(write_=="spark"||write_=="bigquery"?": ":" ")+field(id,"kind");
        if(k=="IntervalSpan")return x()+optional(id,"expression"," TO ");
        if(k=="DataType"){
            auto s=x();auto dot=s.find_last_of('.');if(dot!=s.npos)s=s.substr(dot+1);
            if(s=="TEXT" && write_=="bigquery")s="STRING";
            if(s=="BIGINT" && write_=="bigquery")s="INT64";
            if((s=="VARCHAR"||s=="NVARCHAR")&&(write_=="duckdb"||write_=="sqlite"))s="TEXT";
            if(s=="NVARCHAR"&&write_=="postgres")s="VARCHAR";
            if((s=="VARBYTE"||s=="VARBINARY")&&write_=="postgres")s="BYTEA";
            if(s=="FLOAT"&&write_=="postgres")s="REAL";
            if(s=="MONEY"&&write_=="spark")return "DECIMAL(15, 4)";
            if(a_.get(id,"charset")!=missing)return s+" CHARACTER SET "+field(id,"charset");
            if(s=="INT"&&write_=="sqlite")s="INTEGER";
            auto list=a_.get(id,"expressions");
            if(a_.kind(list)=="IntervalSpan")return "INTERVAL "+sql(list);
            auto params=rest();
            if(s=="ARRAY"&&!params.empty() && (write_=="postgres"||write_=="duckdb"))return params+"[]";
            if((s=="ARRAY"||s=="LIST"||s=="STRUCT"||s=="MAP")&&!params.empty()&&write_!="duckdb")
                return s+"<"+params+">";
            return params.empty()?s:s+"("+params+")";
        }
        if(k=="DataTypeParam"||k=="Var")return x();
        if(k=="Cast"||k=="TryCast"){
            bool safe=(k=="TryCast"||((read_=="spark"||read_=="spark2"||read_=="databricks"||read_=="hive")&&k=="Cast"))
                      && write_!="sqlite"&&write_!="postgres"&&write_!="spark"&& !field(id,"to").starts_with("INTERVAL");
            return std::string(safe?"TRY_CAST(":"CAST(")+x()+" AS "+field(id,"to")+")";
        }
        if(k=="RegexpLike"){
            if(write_=="postgres")return x()+" ~ "+y();
            if(write_=="spark")return x()+" RLIKE "+y();
            return std::string(write_=="duckdb"?"REGEXP_MATCHES(":"REGEXP_LIKE(")+x()+", "+y()+")";
        }
        if(k=="Unhex")return "UNHEX("+x()+")";
        if(k=="LowerHex")return "LOWER(HEX("+x()+"))";
        if(k=="Case"){
            auto s=std::string("CASE")+optional(id,"this"," ");
            for(Id arm:a_.children(a_.get(id,"ifs")))s+=" WHEN "+field(arm,"this")+" THEN "+field(arm,"true");
            append(s,id,"default"," ELSE ");return s+" END";
        }
        if(k=="If")return "CASE WHEN "+x()+" THEN "+field(id,"true")+optional(id,"false"," ELSE ")+" END";
        if(k=="PropertyEQ")return x()+" := "+y();
        if(k=="Struct"){
            std::string s=(write_=="bigquery"?"STRUCT(":"{");
            bool comma=false;
            for(Id item:a_.children(a_.get(id,"expressions"))){
                if(comma)s+=", ";
                comma=true;
                if(a_.kind(item)=="PropertyEQ") {
                    std::string key=a_.name(a_.get(item,"this")),value=field(item,"expression");
                    if(legacy_bq_)value="CAST("+value+" AS VARCHAR)";
                    s+=write_=="bigquery"?value+" AS "+field(item,"this"):quoted(key,'\'','\'')+": "+value;
                }else s+=sql(item);
            }
            return s+(write_=="bigquery"?")":"}");
        }
        if(k=="AtTimeZone") return x()+" AT TIME ZONE "+field(id,"zone");
        if(k=="Interval")return "INTERVAL "+x()+optional(id,"unit"," ");
        if(k=="Bracket")return x()+"["+rest()+"]";
        if(k=="Array"||k=="List"){
            if(k=="List")return "LIST("+rest()+")";
            if(write_=="postgres")return "ARRAY["+rest()+"]";
            if(write_=="duckdb"||write_=="bigquery")return "["+rest()+"]";
            return "ARRAY("+rest()+")";
        }
        if(k=="NullSafeNEQ")return x()+" IS DISTINCT FROM "+y();
        if(k=="ArraySize"){
            if(write_=="postgres"||write_=="harbor")return "ARRAY_LENGTH("+x()+", 1)";
            if(write_=="spark"||write_=="hive"||write_=="databricks")return "SIZE("+x()+")";
            if(write_=="foundry")return "CHANNEL_COUNT("+x()+")";
            return "ARRAY_LENGTH("+x()+")";
        }
        if(k=="UnixToTime"){
            if(write_=="sqlite")return "UNIX_TO_TIME("+x()+", 0)";
            if(write_=="spark"||write_=="bigquery")return "TIMESTAMP_SECONDS("+x()+")";
            if(write_=="tideway")return "EVENT_INSTANT("+x()+")";
            return "TO_TIMESTAMP("+x()+")";
        }
        if(k=="LastDay"&&(write_=="postgres"||write_=="harbor"))
            return "CAST(DATE_TRUNC('MONTH', "+x()+") + INTERVAL '1 MONTH' - INTERVAL '1 DAY' AS DATE)";
        if(k=="SafeDivide"){
            if(write_=="bigquery"||write_=="harbor"||write_=="postgres"||write_=="sqlite")return std::string(write_=="harbor"?"NET_RATIO(":"SAFE_DIVIDE(")+x()+", "+y()+")";
            auto ratio="IF(("+y()+") <> 0, ("+x()+") / ("+y()+"), NULL)";
            return legacy_bq_?"COALESCE("+ratio+", 0)":ratio;
        }
        if(k=="NullSafeEQ")return write_=="switchyard"?"SAME_KEY("+x()+", "+y()+")":x()+" IS NOT DISTINCT FROM "+y();
        if(k=="Exists")return "EXISTS("+x()+")";
        if(k=="Distinct")return "DISTINCT "+rest();
        if(k=="Anonymous")return x()+"("+rest()+")";
        static const std::unordered_map<std::string_view,std::string> names={
            {"RowNumber","ROW_NUMBER"},{"DenseRank","DENSE_RANK"},{"UnixToTime","TO_TIMESTAMP"},
            {"ArraySize","ARRAY_LENGTH"},{"LastDay","LAST_DAY"},{"DateTrunc","DATE_TRUNC"},
            {"TimeToStr","STRFTIME"},{"StrToTime","STRPTIME"},{"DateAdd","DATE_ADD"}};
        std::string f=names.contains(k)?names.at(k):upper(k);
        if(k=="ArraySize"&&write_=="foundry")f="CHANNEL_COUNT";
        if(k=="LastDay"&&write_=="ledger")f="BOOK_CLOSE";
        if(k=="UnixToTime"&&write_=="tideway")f="EVENT_INSTANT";
        if(k=="Greatest"&&write_=="quarry")f="UPPER_ENVELOPE";
        std::string args;
        for(auto key:{"this","expression","expressions","start","length","decimals"}){
            Id v=a_.get(id,key);if(v==missing)continue;
            auto val=sql(v);if(val.empty())continue;
            if(!args.empty())args+=", ";
            args+=val;
        }
        return f+"("+args+")";
    }
};
}
std::string emit(const Tree& tree,std::string_view dialect,bool revised) {
    return Emitter(*tree.arena,dialect,revised).sql(tree.id);
}
}
